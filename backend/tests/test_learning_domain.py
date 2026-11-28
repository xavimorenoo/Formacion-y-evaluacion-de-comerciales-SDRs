from dataclasses import replace
from uuid import uuid4

import pytest

from app.learning.domain.models import LearningFilters, MomentDraft
from app.organizations.domain.authorization import AuthorizationPolicy
from app.organizations.domain.models import Membership
from app.organizations.domain.roles import Permission, Role
from app.shared.errors import AccessDenied, InvalidInput


@pytest.mark.parametrize(
    "options",
    [
        {"title": ""},
        {"title": " leading"},
        {"title": "x" * 161},
        {"explanation": ""},
        {"explanation": "x" * 1001},
        {"objection": "x" * 81},
    ],
)
def test_editorial_moments_reject_empty_or_unbounded_content(options: dict[str, str]) -> None:
    with pytest.raises(InvalidInput):
        values = {"title": "A good question", "explanation": "Opens discovery.", **options}
        MomentDraft(values["title"], values["explanation"], objection=values.get("objection"))


@pytest.mark.parametrize("options", [{"page": 0}, {"page": 10001}, {"search": "x" * 121}])
def test_catalog_pagination_and_search_are_bounded(options: dict[str, object]) -> None:
    with pytest.raises(InvalidInput):
        LearningFilters(**options)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "role, read, propose, publish",
    [
        (Role.ORGANIZATION_ADMIN, True, True, True),
        (Role.SALES_MANAGER, True, True, True),
        (Role.COACH, True, True, False),
        (Role.SDR, True, False, False),
        (Role.CANDIDATE, False, False, False),
    ],
)
def test_learning_capabilities_preserve_editorial_and_candidate_boundaries(
    role: Role,
    read: bool,
    propose: bool,
    publish: bool,
) -> None:
    policy = AuthorizationPolicy()
    member = Membership(uuid4(), uuid4(), uuid4(), "Reader", frozenset({role}), True)
    context = policy.context(member)
    assert (Permission.REPLAY_READ in context.permissions) is read
    assert (Permission.MOMENT_PROPOSE in context.permissions) is propose
    assert (Permission.REPLAY_PUBLISH in context.permissions) is publish
    with pytest.raises(AccessDenied):
        policy.context(replace(member, active=False))
