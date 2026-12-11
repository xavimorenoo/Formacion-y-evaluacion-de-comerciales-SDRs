"""Organization persistence with explicit tenant predicates on every resource lookup."""

from uuid import UUID, uuid4

from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.identity.infrastructure.tables import users
from app.organizations.domain.models import Membership, Organization, OrganizationContext
from app.organizations.domain.roles import Permission, Role
from app.organizations.infrastructure.tables import (
    audit_events,
    membership_roles,
    memberships,
    organizations,
)
from app.shared.errors import ResourceNotFound
from app.shared.persistence.context import set_context


class SqlOrganizations:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_own(self, user_id: UUID) -> list[Organization]:
        rows = await self._session.execute(
            select(
                organizations.c.id,
                organizations.c.name,
                organizations.c.slug,
            )
            .join(memberships, memberships.c.organization_id == organizations.c.id)
            .where(
                memberships.c.user_id == user_id,
                memberships.c.active,
                organizations.c.active,
            )
            .order_by(organizations.c.name, organizations.c.id)
        )
        return [Organization(*row) for row in rows]

    async def own_membership(self, user_id: UUID, organization_id: UUID) -> Membership | None:
        member_id = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.user_id == user_id,
                memberships.c.organization_id == organization_id,
            )
        )
        return await self.get_member(organization_id, member_id) if member_id else None

    async def set_context(self, context: OrganizationContext) -> None:
        await set_context(
            self._session,
            organization_id=str(context.organization_id),
            can_read_members=str(Permission.MEMBERS_READ in context.permissions).lower(),
            can_manage_members=str(Permission.MEMBERS_MANAGE in context.permissions).lower(),
            can_update_organization=str(
                Permission.ORGANIZATION_UPDATE in context.permissions
            ).lower(),
            can_read_audit=str(Permission.AUDIT_READ in context.permissions).lower(),
        )

    async def get(self, organization_id: UUID) -> Organization:
        row = (
            await self._session.execute(
                select(
                    organizations.c.id,
                    organizations.c.name,
                    organizations.c.slug,
                ).where(organizations.c.id == organization_id, organizations.c.active)
            )
        ).one_or_none()
        if row is None:
            raise ResourceNotFound("La organización no está disponible.")
        return Organization(*row)

    async def create(self, user_id: UUID, name: str, slug: str) -> Organization:
        organization = Organization(uuid4(), name, slug)
        await self.set_context(OrganizationContext(user_id, organization.id, frozenset(Permission)))
        await self._session.execute(
            insert(organizations).values(
                id=organization.id,
                name=name,
                slug=slug,
                created_by=user_id,
            )
        )
        await self.add_member(organization.id, user_id, frozenset({Role.ORGANIZATION_ADMIN}))
        return organization

    async def rename(self, organization_id: UUID, name: str) -> Organization:
        await self._session.execute(
            update(organizations).where(organizations.c.id == organization_id).values(name=name)
        )
        return await self.get(organization_id)

    async def list_members(self, organization_id: UUID) -> list[Membership]:
        rows = (
            (
                await self._session.execute(
                    select(
                        memberships.c.id,
                        memberships.c.organization_id,
                        memberships.c.user_id,
                        users.c.display_name,
                        memberships.c.active,
                        membership_roles.c.role_code,
                    )
                    .join(users, users.c.id == memberships.c.user_id)
                    .outerjoin(
                        membership_roles,
                        (membership_roles.c.membership_id == memberships.c.id)
                        & (membership_roles.c.organization_id == memberships.c.organization_id),
                    )
                    .where(memberships.c.organization_id == organization_id)
                    .order_by(
                        users.c.display_name,
                        memberships.c.id,
                    )
                )
            )
            .mappings()
            .all()
        )
        result: dict[UUID, Membership] = {}
        for row in rows:
            existing = result.get(row["id"])
            roles = existing.roles if existing else frozenset()
            if row["role_code"]:
                roles = roles | {Role(row["role_code"])}
            result[row["id"]] = Membership(
                row["id"],
                row["organization_id"],
                row["user_id"],
                row["display_name"],
                roles,
                row["active"],
            )
        return list(result.values())

    async def get_member(self, organization_id: UUID, membership_id: UUID) -> Membership | None:
        # The query still carries both identifiers; never retrieve by resource ID alone.
        row = (
            (
                await self._session.execute(
                    select(
                        memberships.c.id,
                        memberships.c.user_id,
                        memberships.c.active,
                        users.c.display_name,
                    )
                    .join(users, users.c.id == memberships.c.user_id)
                    .where(
                        memberships.c.organization_id == organization_id,
                        memberships.c.id == membership_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        role_codes = (
            await self._session.scalars(
                select(membership_roles.c.role_code).where(
                    membership_roles.c.organization_id == organization_id,
                    membership_roles.c.membership_id == membership_id,
                )
            )
        ).all()
        return Membership(
            row["id"],
            organization_id,
            row["user_id"],
            row["display_name"],
            frozenset(Role(code) for code in role_codes),
            row["active"],
        )

    async def change_member(
        self, organization_id: UUID, membership_id: UUID, roles: frozenset[Role], active: bool
    ) -> Membership:
        await self._session.execute(
            update(memberships)
            .where(
                memberships.c.organization_id == organization_id,
                memberships.c.id == membership_id,
            )
            .values(active=active)
        )
        await self._session.execute(
            delete(membership_roles).where(
                membership_roles.c.organization_id == organization_id,
                membership_roles.c.membership_id == membership_id,
            )
        )
        await self._session.execute(
            insert(membership_roles),
            [
                {
                    "organization_id": organization_id,
                    "membership_id": membership_id,
                    "role_code": role,
                }
                for role in sorted(roles)
            ],
        )
        member = await self.get_member(organization_id, membership_id)
        if member is None:
            raise ResourceNotFound("La membresía no está disponible.")
        return member

    async def add_member(
        self, organization_id: UUID, user_id: UUID, roles: frozenset[Role]
    ) -> Membership:
        membership_id = uuid4()
        await self._session.execute(
            insert(memberships).values(
                id=membership_id,
                organization_id=organization_id,
                user_id=user_id,
            )
        )
        return await self.change_member(organization_id, membership_id, roles, True)

    async def lock_organization(self, organization_id: UUID) -> None:
        # Same lock for assignments and membership changes; managers need no UPDATE
        # permission on organization rows to participate in this serialization.
        # FOR NO KEY UPDATE permits foreign-key checks from simulation audit writes.
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:organization_id, 0))"),
            {"organization_id": str(organization_id)},
        )
        await self._session.execute(
            select(organizations.c.id)
            .where(
                organizations.c.id == organization_id,
                organizations.c.active,
            )
            .with_for_update(key_share=True)
        )

    async def admin_count(self, organization_id: UUID) -> int:
        return int(
            (
                await self._session.scalar(
                    select(func.count())
                    .select_from(
                        memberships.join(
                            membership_roles,
                            (memberships.c.id == membership_roles.c.membership_id)
                            & (memberships.c.organization_id == membership_roles.c.organization_id),
                        )
                    )
                    .where(
                        memberships.c.organization_id == organization_id,
                        memberships.c.active,
                        membership_roles.c.role_code == Role.ORGANIZATION_ADMIN,
                    )
                )
            )
            or 0
        )

    async def audit(
        self, organization_id: UUID, actor_id: UUID, action: str, target_id: UUID
    ) -> None:
        await self._session.execute(
            insert(audit_events).values(
                id=uuid4(),
                organization_id=organization_id,
                actor_id=actor_id,
                action=action,
                target_id=target_id,
            )
        )
