import asyncio
from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.shared.persistence.context import set_context
from app.shared.persistence.database import Database
from tests.local_identity import LocalIdentity, local_sql

pytestmark = pytest.mark.integration


@pytest.fixture
async def identity() -> AsyncIterator[LocalIdentity]:
    key = LocalIdentity.admin_key()
    app = create_app(Settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api,
        httpx.AsyncClient(
            base_url="http://127.0.0.1:15421/auth/v1",
            headers={"apikey": key, "Authorization": "Bearer " + key},
        ) as auth,
    ):
        fixture = LocalIdentity(auth, api)
        try:
            yield fixture
        finally:
            await fixture.cleanup()


async def test_real_login_profile_logout_and_editable_metadata(identity: LocalIdentity) -> None:
    token, profile = await identity.account()
    assert profile["platform_roles"] == []
    assert (await identity.api.get("/v1/me")).status_code == 401
    response = await identity.api.patch(
        "/v1/me", headers=identity.headers(token), json={"display_name": "  Xavier prueba  "}
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "Xavier prueba"
    assert response.headers["cache-control"] == "no-store"
    logout = await identity.auth.post("/logout", headers=identity.headers(token))
    assert logout.status_code == 204
    assert (await identity.api.get("/v1/me", headers=identity.headers(token))).status_code == 401


async def test_tenant_ids_cannot_read_or_write_another_organization(
    identity: LocalIdentity,
) -> None:
    token_a, _ = await identity.account()
    token_b, profile_b = await identity.account()
    org_a = await identity.organization(token_a)
    org_b = await identity.organization(token_b)
    path_a = "/v1/organizations/" + org_a["id"]
    path_b = "/v1/organizations/" + org_b["id"]
    headers = identity.headers(token_a)
    assert (await identity.api.get(path_b, headers=headers)).status_code == 404
    assert (await identity.api.get(path_b + "/members", headers=headers)).status_code == 404
    assert (
        await identity.api.patch(path_b, headers=headers, json={"name": "Intrusion"})
    ).status_code == 404
    assert (
        await identity.api.post(
            path_b + "/members",
            headers=headers,
            json={"user_id": profile_b["id"], "roles": ["SDR"]},
        )
    ).status_code == 404
    member_b = (
        await identity.api.get(path_b + "/members", headers=identity.headers(token_b))
    ).json()[0]
    assert (
        await identity.api.patch(
            path_a + "/members/" + member_b["id"],
            headers=headers,
            json={"roles": ["SDR"], "active": False},
        )
    ).status_code == 404
    response = await identity.api.get(path_a, headers={**headers, "X-Organization-ID": org_b["id"]})
    assert response.json()["id"] == org_a["id"]
    assert (await identity.api.get("/v1/organizations", headers=headers)).json() == [org_a]


async def test_roles_candidate_exclusion_and_membership_revocation(identity: LocalIdentity) -> None:
    admin, _ = await identity.account()
    candidate, person = await identity.account()
    organization = await identity.organization(admin)
    path = "/v1/organizations/" + organization["id"]
    headers = identity.headers(admin)
    for roles in (["SuperAdmin"], ["Candidate", "SDR"], []):
        result = await identity.api.post(
            path + "/members", headers=headers, json={"user_id": person["id"], "roles": roles}
        )
        assert result.status_code == 422
    added = await identity.api.post(
        path + "/members", headers=headers, json={"user_id": person["id"], "roles": ["Candidate"]}
    )
    assert added.status_code == 201, added.text
    member = added.json()
    assert (await identity.api.get(path, headers=identity.headers(candidate))).status_code == 200
    assert (
        await identity.api.get(path + "/members", headers=identity.headers(candidate))
    ).status_code == 403
    revoked = await identity.api.patch(
        path + "/members/" + member["id"],
        headers=headers,
        json={"roles": ["Candidate"], "active": False},
    )
    assert revoked.status_code == 200
    assert (await identity.api.get(path, headers=identity.headers(candidate))).status_code == 404
    own = next(
        item
        for item in (await identity.api.get(path + "/members", headers=headers)).json()
        if item["id"] != member["id"]
    )
    assert (
        await identity.api.patch(
            path + "/members/" + own["id"], headers=headers, json={"roles": ["SDR"], "active": True}
        )
    ).status_code == 409


async def test_superadmin_requires_explicit_audited_support(identity: LocalIdentity) -> None:
    admin, _ = await identity.account()
    support, person = await identity.account()
    organization = await identity.organization(admin)
    path = "/v1/support/organizations/" + organization["id"]
    headers = identity.headers(support)
    assert (await identity.api.post(path, headers=headers)).status_code == 403
    user_id = str(UUID(person["id"]))
    local_sql(
        "INSERT INTO pein.platform_user_roles (user_id, role_code) "
        f"VALUES ('{user_id}', 'SuperAdmin')"
    )
    assert (await identity.api.get("/v1/organizations", headers=headers)).json() == []
    assert (
        await identity.api.get("/v1/organizations/" + organization["id"], headers=headers)
    ).status_code == 404
    assert (await identity.api.post(path, headers=headers)).status_code == 200
    assert (
        local_sql(
            f"SELECT count(*) FROM pein.audit_events WHERE actor_id = '{user_id}' "
            "AND action = 'platform.support'"
        )
        == "1"
    )


async def test_rls_denies_without_context_and_runtime_cannot_read_auth_secrets(
    identity: LocalIdentity,
) -> None:
    token, profile = await identity.account()
    organization = await identity.organization(token)
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as first, first.begin():
            await set_context(first, user_id=profile["id"], organization_id=organization["id"])
            assert (await first.scalar(text("SELECT count(*) FROM pein.organizations"))) == 1
        async with database.sessions() as session:
            for table in (
                "users",
                "organizations",
                "organization_memberships",
                "membership_roles",
                "audit_events",
            ):
                assert (await session.scalar(text(f"SELECT count(*) FROM pein.{table}"))) == 0
            assert (await session.scalar(text("SELECT count(id) FROM auth.sessions"))) == 0
            with pytest.raises(ProgrammingError):
                async with session.begin_nested():
                    await session.execute(text("SELECT refresh_token_hmac_key FROM auth.sessions"))
    finally:
        await database.close()


async def test_concurrent_demotions_preserve_the_last_administrator(
    identity: LocalIdentity,
) -> None:
    first, first_profile = await identity.account()
    second, second_profile = await identity.account()
    organization = await identity.organization(first)
    path = "/v1/organizations/" + organization["id"] + "/members"
    response = await identity.api.post(
        path,
        headers=identity.headers(first),
        json={
            "user_id": second_profile["id"],
            "roles": ["OrganizationAdmin"],
        },
    )
    assert response.status_code == 201
    members = (await identity.api.get(path, headers=identity.headers(first))).json()
    first_id = next(member["id"] for member in members if member["user_id"] == first_profile["id"])
    second_id = response.json()["id"]
    results = await asyncio.gather(
        *(
            identity.api.patch(
                path + "/" + member_id,
                headers=identity.headers(token),
                json={"roles": ["SDR"], "active": True},
            )
            for token, member_id in ((first, first_id), (second, second_id))
        )
    )
    assert sorted(result.status_code for result in results) == [200, 409]


@pytest.mark.parametrize("role,can_read", [("SalesManager", True), ("Coach", True), ("SDR", False)])
async def test_staff_permissions_are_enforced_by_api(
    identity: LocalIdentity,
    role: str,
    can_read: bool,
) -> None:
    admin, _ = await identity.account()
    staff, person = await identity.account()
    organization = await identity.organization(admin)
    path = "/v1/organizations/" + organization["id"]
    added = await identity.api.post(
        path + "/members",
        headers=identity.headers(admin),
        json={"user_id": person["id"], "roles": [role]},
    )
    assert added.status_code == 201
    headers = identity.headers(staff)
    assert (await identity.api.get(path + "/members", headers=headers)).status_code == (
        200 if can_read else 403
    )
    assert (
        await identity.api.patch(path, headers=headers, json={"name": "Forbidden"})
    ).status_code == 403
    assert (
        await identity.api.patch(
            path + "/members/" + added.json()["id"],
            headers=headers,
            json={"roles": ["OrganizationAdmin"], "active": True},
        )
    ).status_code == 403
