from uuid import uuid4

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.identity.domain.models import User, VerifiedIdentity
from app.identity.infrastructure.tables import users
from app.shared.errors import AuthenticationRequired
from app.shared.persistence.context import set_context


class SqlUsers:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def resolve(self, identity: VerifiedIdentity) -> User:
        await set_context(
            self._session, auth_subject=str(identity.subject), session_id=str(identity.session_id)
        )
        valid = await self._session.scalar(
            text(
                "SELECT id FROM auth.sessions WHERE id = :session AND user_id = :subject "
                "AND (not_after IS NULL OR not_after > now())"
            ),
            {"session": identity.session_id, "subject": identity.subject},
        )
        if valid is None:
            raise AuthenticationRequired("La sesión ha terminado. Vuelve a entrar.")
        await self._session.execute(
            insert(users)
            .values(
                id=uuid4(),
                auth_subject=identity.subject,
                email=identity.email,
                display_name=identity.email.split("@", 1)[0][:100],
            )
            .on_conflict_do_nothing(index_elements=[users.c.auth_subject])
        )
        row = (
            (
                await self._session.execute(
                    select(users).where(users.c.auth_subject == identity.subject)
                )
            )
            .mappings()
            .one()
        )
        if not row["active"]:
            raise AuthenticationRequired("La cuenta está desactivada.")
        await set_context(
            self._session,
            user_id=str(row["id"]),
            verified_email=identity.email.lower(),
            invitation_hash="",
            can_claim_candidate="false",
            can_manage_hiring="false",
            hiring_profile="false",
            hiring_slot_id="",
            hiring_simulation_id="",
            hiring_version_id="",
            hiring_report="false",
        )
        return User(row["id"], row["display_name"], identity.email, row["active"])

    async def update_name(self, user: User, display_name: str) -> User:
        await self._session.execute(
            update(users).where(users.c.id == user.id).values(display_name=display_name)
        )
        return User(user.id, display_name, user.email, user.active)
