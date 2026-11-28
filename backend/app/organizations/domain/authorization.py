from app.organizations.domain.models import Membership, OrganizationContext
from app.organizations.domain.roles import ROLE_PERMISSIONS, Permission
from app.shared.errors import AccessDenied


class AuthorizationPolicy:
    def context(self, membership: Membership) -> OrganizationContext:
        if not membership.active:
            raise AccessDenied("La membresía no está activa.")
        permissions = frozenset(
            permission for role in membership.roles for permission in ROLE_PERMISSIONS[role]
        )
        return OrganizationContext(membership.user_id, membership.organization_id, permissions)

    def require(self, context: OrganizationContext, permission: Permission) -> None:
        if permission not in context.permissions:
            raise AccessDenied("No tienes permiso para realizar esta acción.")
