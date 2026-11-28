from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.bootstrap.settings import Settings
from app.scenarios.application.generation import GeneratedContent, GenerationBrief
from app.scenarios.infrastructure.generator import LLMScenarioGenerator
from app.shared.persistence.database import Database
from tests.local_identity import LocalIdentity, local_sql
from tests.test_scenario_integration import identity as identity

pytestmark = pytest.mark.integration

DESCRIPTION = (
    "Practicar descubrimiento de procesos, problemas e impacto en una empresa industrial ficticia."
)


def editable(draft: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in draft.items()
        if key
        not in {
            "generation",
            "validation_issues",
            "updated_by",
            "updated_at",
        }
    }


async def test_generated_draft_round_trip_manual_review_quality_and_sealed_publication(
    identity: LocalIdentity,
) -> None:
    token, _ = await identity.account()
    org = await identity.organization(token)
    headers = identity.headers(token)
    base = f"/v1/organizations/{org['id']}/scenarios"
    response = await identity.api.post(
        f"{base}/generate-draft",
        headers=headers,
        json={"description": DESCRIPTION, "difficulty": "MEDIUM"},
    )
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    initial = response.json()
    assert initial["status"] == "DRAFT" and initial["versions"] == []
    assert initial["draft"]["validation_issues"] == []
    assert initial["draft"]["generation"]["provider"] == "fake"
    assert len(initial["draft"]["generation"]["outcomes"]) == 2
    path = f"{base}/{initial['id']}"
    assert (await identity.api.get(path, headers=headers)).json() == initial
    assert (
        local_sql(
            f"SELECT count(*) FROM pein.scenario_versions WHERE scenario_id='{initial['id']}'"
        )
        == "0"
    )
    denied = await identity.api.post(f"{path}/publish", headers=headers, json={"revision": 1})
    assert denied.status_code == 409
    changes = editable(initial["draft"])
    changes["title"] = "Descubrimiento revisado por el manager"
    changes["facts"][0]["spin_layer"] = "PROBLEM"
    updated = await identity.api.put(f"{path}/draft", headers=headers, json=changes)
    assert updated.status_code == 200, updated.text
    assert updated.json()["draft"]["generation"] == initial["draft"]["generation"]
    assert "SPIN" in " ".join(updated.json()["draft"]["validation_issues"])
    invalid = await identity.api.post(
        f"{path}/publish", headers=headers, json={"revision": 2, "reviewed_generation": True}
    )
    assert invalid.status_code == 422
    changes["revision"] = 2
    changes["facts"][0]["spin_layer"] = "SITUATION"
    fixed = await identity.api.put(f"{path}/draft", headers=headers, json=changes)
    assert fixed.status_code == 200 and fixed.json()["draft"]["validation_issues"] == []
    forced_metadata = dict(changes, revision=3, generation=None)
    assert (
        await identity.api.put(f"{path}/draft", headers=headers, json=forced_metadata)
    ).status_code == 422
    assert (
        await identity.api.post(
            f"{path}/publish", headers=headers, json={"revision": 3, "reviewed_generation": True}
        )
    ).status_code == 201
    published = (await identity.api.get(path, headers=headers)).json()
    assert published["status"] == "PUBLISHED" and len(published["versions"]) == 1
    assert published["draft"]["generation"] == initial["draft"]["generation"]
    settings = Settings()
    assert settings.database_url is not None
    db = Database(settings.database_url.get_secret_value())
    try:
        async with db.sessions() as session:
            rights = await session.execute(
                text(
                    "SELECT has_column_privilege(current_user,"
                    "'pein.scenario_drafts','generation','UPDATE')"
                )
            )
            assert rights.scalar_one() is False
    finally:
        await db.close()


async def test_generation_checks_auth_tenant_and_roles_before_provider(
    identity: LocalIdentity, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, _ = await identity.account()
    other, _ = await identity.account()
    org = await identity.organization(owner)
    payload = {"description": DESCRIPTION, "difficulty": "EASY"}
    path = f"/v1/organizations/{org['id']}/scenarios/generate-draft"

    async def forbidden(
        self: LLMScenarioGenerator, brief: GenerationBrief, organization: UUID
    ) -> GeneratedContent:
        raise AssertionError("Unauthorized request reached provider")

    monkeypatch.setattr(LLMScenarioGenerator, "generate", forbidden)
    assert (await identity.api.post(path, json=payload)).status_code == 401
    assert (
        await identity.api.post(path, headers=identity.headers(other), json=payload)
    ).status_code == 404
    for role in ["SDR", "Coach", "Candidate"]:
        token, profile = await identity.account()
        membership = uuid4()
        local_sql(
            "INSERT INTO pein.organization_memberships(id,organization_id,user_id) "
            f"VALUES ('{membership}','{org['id']}','{profile['id']}'); "
            "INSERT INTO pein.membership_roles(organization_id,membership_id,role_code) "
            f"VALUES ('{org['id']}','{membership}','{role}');"
        )
        assert (
            await identity.api.post(path, headers=identity.headers(token), json=payload)
        ).status_code == 403
    for invalid in [
        dict(payload, publish=True),
        dict(payload, organization_id=org["id"]),
        dict(payload, difficulty="CUSTOM"),
        dict(payload, description="short"),
    ]:
        assert (
            await identity.api.post(path, headers=identity.headers(owner), json=invalid)
        ).status_code == 422
    assert (
        local_sql(f"SELECT count(*) FROM pein.scenarios WHERE organization_id='{org['id']}'") == "0"
    )
