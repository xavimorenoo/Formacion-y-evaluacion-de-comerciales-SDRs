from datetime import timedelta
from uuid import uuid4

import pytest

from app.hiring.domain.models import Assessment, ResultsPolicy, invitation_hash, validate_invitation
from app.scenarios.domain.models import utc_now
from app.shared.errors import AccessDenied, InvalidInput


def test_invitation_requires_two_or_three_distinct_versions_and_bounded_expiry() -> None:
    now = utc_now()
    versions = (uuid4(), uuid4())
    assert validate_invitation(
        " Candidate ", "PERSON@EXAMPLE.TEST", versions, now + timedelta(days=30), now
    ) == ("Candidate", "person@example.test")
    for battery in ((), versions[:1], versions + versions, (versions[0], versions[0])):
        with pytest.raises(InvalidInput):
            validate_invitation(
                "Person", "person@example.test", battery, now + timedelta(days=1), now
            )
    for expiry in (
        now,
        now - timedelta(seconds=1),
        now + timedelta(days=30, seconds=1),
        now.replace(tzinfo=None),
    ):
        with pytest.raises(InvalidInput):
            validate_invitation("Person", "person@example.test", versions, expiry, now)
    for name, email in (
        ("", "person@example.test"),
        ("A" * 101, "person@example.test"),
        ("Person", "bad email"),
    ):
        with pytest.raises(InvalidInput):
            validate_invitation(name, email, versions, now + timedelta(days=1), now)


def test_token_is_hashed_and_rejects_malformed_links() -> None:
    digest = invitation_hash("a" * 43)
    assert len(digest) == 64 and digest != "a" * 43
    assert digest != invitation_hash("b" * 43)
    for invalid in ("a" * 39, "a" * 101, "<script>" * 6, "a b" * 15):
        with pytest.raises(InvalidInput):
            invitation_hash(invalid)


def test_assessment_expiry_is_exclusive_and_revocation_is_immediate() -> None:
    now = utc_now()
    item = Assessment(
        uuid4(),
        uuid4(),
        "Person",
        "person@example.test",
        "a" * 64,
        now,
        now + timedelta(seconds=1),
        ResultsPolicy.WITHHELD,
    )
    item.require_available(now)
    with pytest.raises(AccessDenied):
        item.require_available(item.expires_at)
    from dataclasses import replace

    with pytest.raises(AccessDenied):
        replace(item, revoked_at=now).require_available(now)
