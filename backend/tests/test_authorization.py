from uuid import uuid4

import pytest

from app.organizations.domain.authorization import AuthorizationPolicy
from app.organizations.domain.models import Membership
from app.organizations.domain.roles import Permission, Role, validate_roles
from app.shared.errors import AccessDenied, InvalidInput


def membership(role: Role, *, active: bool = True) -> Membership:
    return Membership(uuid4(), uuid4(), uuid4(), "Test", frozenset({role}), active)


@pytest.mark.parametrize("role", [Role.SDR, Role.CANDIDATE, Role.COACH, Role.SALES_MANAGER])
def test_only_organization_admin_manages_memberships(role: Role) -> None:
    policy = AuthorizationPolicy()
    with pytest.raises(AccessDenied):
        policy.require(policy.context(membership(role)), Permission.MEMBERS_MANAGE)


def test_admin_permissions_still_require_an_active_membership() -> None:
    policy = AuthorizationPolicy()
    admin = membership(Role.ORGANIZATION_ADMIN)
    context = policy.context(admin)
    policy.require(context, Permission.MEMBERS_MANAGE)
    assert context.organization_id == admin.organization_id
    with pytest.raises(AccessDenied):
        policy.context(membership(Role.ORGANIZATION_ADMIN, active=False))


def test_candidate_does_not_receive_staff_directory_permissions() -> None:
    policy = AuthorizationPolicy()
    with pytest.raises(AccessDenied):
        policy.require(policy.context(membership(Role.CANDIDATE)), Permission.MEMBERS_READ)


@pytest.mark.parametrize("role", [Role.ORGANIZATION_ADMIN, Role.SALES_MANAGER])
def test_scenario_publish_is_limited_to_scenario_managers(role: Role) -> None:
    AuthorizationPolicy().require(
        AuthorizationPolicy().context(membership(role)), Permission.SCENARIO_PUBLISH
    )


@pytest.mark.parametrize("role", [Role.COACH, Role.SDR, Role.CANDIDATE])
def test_non_managers_cannot_publish_scenarios(role: Role) -> None:
    with pytest.raises(AccessDenied):
        AuthorizationPolicy().require(
            AuthorizationPolicy().context(membership(role)), Permission.SCENARIO_PUBLISH
        )


@pytest.mark.parametrize("role", [Role.COACH, Role.SDR])
def test_staff_can_read_scenarios(role: Role) -> None:
    AuthorizationPolicy().require(
        AuthorizationPolicy().context(membership(role)), Permission.SCENARIO_READ
    )


def test_candidate_cannot_browse_the_scenario_catalog() -> None:
    with pytest.raises(AccessDenied):
        AuthorizationPolicy().require(
            AuthorizationPolicy().context(membership(Role.CANDIDATE)),
            Permission.SCENARIO_READ,
        )


@pytest.mark.parametrize(
    "staff", [Role.SDR, Role.COACH, Role.SALES_MANAGER, Role.ORGANIZATION_ADMIN]
)
def test_candidate_cannot_be_combined_with_a_staff_role(staff: Role) -> None:
    with pytest.raises(InvalidInput):
        validate_roles(frozenset({Role.CANDIDATE, staff}))


def test_a_membership_requires_a_role() -> None:
    with pytest.raises(InvalidInput):
        validate_roles(frozenset())
