"""Real local Auth fixtures with scoped cleanup. Never targets a hosted project."""

import json
import secrets
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict
from uuid import UUID

import httpx

from app.bootstrap.settings import Settings


class TestProfile(TypedDict):
    id: str
    display_name: str
    email: str
    platform_roles: list[str]


def local_sql(statement: str) -> str:
    result = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "supabase_db_pein-local",
            "psql",
            "-U",
            "supabase_admin",
            "-d",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
        ],
        input=statement,
        text=True,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


@dataclass
class LocalIdentity:
    auth: httpx.AsyncClient
    api: httpx.AsyncClient
    subjects: list[UUID] = field(default_factory=list)

    @classmethod
    def admin_key(cls) -> str:
        settings = Settings()
        if settings.supabase_url != "http://127.0.0.1:15421":
            raise ValueError("Integration tests require Pein local Supabase on port 15421")
        root = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            [
                "node",
                str(root / "node_modules/supabase/dist/supabase.js"),
                "status",
                "-o",
                "json",
                "--workdir",
                str(root / "infra"),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return str(json.loads(result.stdout)["SERVICE_ROLE_KEY"])

    async def account(self) -> tuple[str, TestProfile]:
        email = "pein-test-" + secrets.token_hex(10) + "@example.test"
        password = secrets.token_urlsafe(32)
        response = await self.auth.post(
            "/admin/users",
            json={
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"role": "SuperAdmin"},
            },
        )
        assert response.status_code == 200, "Local Auth test account creation failed"
        self.subjects.append(UUID(response.json()["id"]))
        response = await self.auth.post(
            "/token?grant_type=password",
            json={
                "email": email,
                "password": password,
            },
        )
        assert response.status_code == 200, "Local Auth password login failed"
        token = str(response.json()["access_token"])
        profile = await self.api.get("/v1/me", headers=self.headers(token))
        assert profile.status_code == 200, profile.text
        return token, profile.json()

    @staticmethod
    def headers(token: str) -> dict[str, str]:
        return {"Authorization": "Bearer " + token}

    async def organization(self, token: str) -> dict[str, str]:
        response = await self.api.post(
            "/v1/organizations",
            headers=self.headers(token),
            json={
                "name": "Integration team",
                "slug": "test-" + secrets.token_hex(10),
            },
        )
        assert response.status_code == 201, response.text
        return response.json()  # type: ignore[no-any-return]

    async def cleanup(self) -> None:
        if not self.subjects:
            return
        subjects = ",".join("'" + str(subject) + "'::uuid" for subject in self.subjects)
        users = f"SELECT id FROM pein.users WHERE auth_subject IN ({subjects})"
        orgs = f"SELECT id FROM pein.organizations WHERE created_by IN ({users})"
        local_sql(f"""BEGIN;
            SET CONSTRAINTS ALL DEFERRED;
            SET LOCAL app.allow_sealed_scenario_cleanup = 'true';
            DELETE FROM pein.candidate_slots WHERE organization_id IN ({orgs});
            DELETE FROM pein.candidate_assessments WHERE organization_id IN ({orgs});
            DELETE FROM pein.simulations WHERE organization_id IN ({orgs});
            DELETE FROM pein.scenario_assignments WHERE organization_id IN ({orgs});
            DELETE FROM pein.scenario_objections WHERE organization_id IN ({orgs});
            DELETE FROM pein.scenario_fact_dependencies WHERE organization_id IN ({orgs});
            DELETE FROM pein.scenario_facts WHERE organization_id IN ({orgs});
            DELETE FROM pein.scenario_versions WHERE organization_id IN ({orgs});
            DELETE FROM pein.scenario_drafts WHERE organization_id IN ({orgs});
            DELETE FROM pein.scenarios WHERE organization_id IN ({orgs});
            DELETE FROM pein.prospect_personas WHERE organization_id IN ({orgs});
            DELETE FROM pein.audit_events WHERE organization_id IN ({orgs});
            DELETE FROM pein.membership_roles WHERE organization_id IN ({orgs});
            DELETE FROM pein.organization_memberships WHERE organization_id IN ({orgs});
            DELETE FROM pein.organizations WHERE id IN ({orgs});
            DELETE FROM pein.platform_user_roles WHERE user_id IN ({users});
            DELETE FROM pein.users WHERE id IN ({users});
            COMMIT;""")
        for subject in self.subjects:
            response = await self.auth.delete("/admin/users/" + str(subject))
            assert response.status_code == 200, "Local Auth test account cleanup failed"
