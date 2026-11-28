"""Resumable local demo accounts. Passwords stay in an ignored, private file."""

import json
import os
import secrets
import subprocess
from asyncio import to_thread
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx

from app.bootstrap.async_runtime import run_async
from app.bootstrap.settings import Settings

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / ".cache" / "demo-accounts.json"


async def seed(accounts: list[dict[str, Any]], secret: str) -> None:
    settings = Settings()
    if settings.supabase_url != "http://127.0.0.1:15421":
        raise ValueError("Demo seed only supports local Pein")
    async with (
        httpx.AsyncClient(
            base_url=settings.supabase_url + "/auth/v1",
            timeout=10,
            headers={"apikey": secret, "Authorization": "Bearer " + secret},
        ) as auth,
        httpx.AsyncClient(base_url="http://127.0.0.1:8000/v1", timeout=10) as api,
    ):
        (await api.get("/auth/config")).raise_for_status()
        members: dict[str, list[dict[str, Any]]] = {}
        admins: dict[str, tuple[str, str]] = {}
        sessions: list[str] = []
        for account in accounts:
            credentials = {"email": account["email"], "password": account["password"]}
            login = await auth.post("/token?grant_type=password", json=credentials)
            if login.status_code == 400:
                created = await auth.post(
                    "/admin/users", json={**credentials, "email_confirm": True}
                )
                created.raise_for_status()
                login = await auth.post("/token?grant_type=password", json=credentials)
            login.raise_for_status()
            token = login.json()["access_token"]
            sessions.append(token)
            headers = {"Authorization": "Bearer " + token}
            response = await api.get("/me", headers=headers)
            response.raise_for_status()
            user_id = str(UUID(response.json()["id"]))
            response = await api.patch(
                "/me", headers=headers, json={"display_name": account["name"]}
            )
            response.raise_for_status()
            if account["role"] == "OrganizationAdmin":
                response = await api.get("/organizations", headers=headers)
                response.raise_for_status()
                org = next(
                    (item for item in response.json() if item["slug"] == account["slug"]), None
                )
                if org is None:
                    response = await api.post(
                        "/organizations",
                        headers=headers,
                        json={
                            "name": account["organization"],
                            "slug": account["slug"],
                        },
                    )
                    response.raise_for_status()
                    org = response.json()
                admins[account["slug"]] = (token, org["id"])
                if account["name"] == "admin":
                    await to_thread(
                        subprocess.run,
                        [
                            "node",
                            str(ROOT / "scripts/admin-local.mjs"),
                            "grant-superadmin",
                            user_id,
                        ],
                        check=True,
                        capture_output=True,
                    )
            members.setdefault(account["slug"], []).append(
                {"user_id": user_id, "role": account["role"]}
            )
        for slug, group in members.items():
            token, org_id = admins[slug]
            headers = {"Authorization": "Bearer " + token}
            response = await api.get(f"/organizations/{org_id}/members", headers=headers)
            response.raise_for_status()
            existing = {item["user_id"] for item in response.json()}
            for member in group:
                if member["user_id"] not in existing:
                    response = await api.post(
                        f"/organizations/{org_id}/members",
                        headers=headers,
                        json={"user_id": member["user_id"], "roles": [member["role"]]},
                    )
                    response.raise_for_status()
        for token in sessions:
            (
                await auth.post("/logout", headers={"Authorization": "Bearer " + token})
            ).raise_for_status()
    print("Demo ready: Acme Sales and Norte Sales. Private credentials: .cache/demo-accounts.json")


def accounts() -> list[dict[str, Any]]:
    OUTPUT.parent.mkdir(exist_ok=True)
    if not OUTPUT.exists():
        people = [
            ("admin", "OrganizationAdmin", "Acme Sales", "acme-sales"),
            ("manager", "SalesManager", "Acme Sales", "acme-sales"),
            ("coach", "Coach", "Acme Sales", "acme-sales"),
            ("sdr", "SDR", "Acme Sales", "acme-sales"),
            ("candidate", "Candidate", "Acme Sales", "acme-sales"),
            ("other-admin", "OrganizationAdmin", "Norte Sales", "norte-sales"),
        ]
        data = [
            {
                "email": name + "@demo.pein.test",
                "name": name,
                "password": secrets.token_urlsafe(32),
                "role": role,
                "organization": org,
                "slug": slug,
            }
            for name, role, org, slug in people
        ]
        descriptor = os.open(OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
    result: list[dict[str, Any]] = json.loads(OUTPUT.read_text(encoding="utf-8"))
    return result


def main() -> None:
    try:
        run_async(seed(accounts(), os.environ["PEIN_LOCAL_SUPABASE_SECRET"]))
    except (httpx.HTTPError, ValueError, subprocess.CalledProcessError):
        raise SystemExit(
            "Demo seed failed. Check local infrastructure/API and retained demo credentials."
        ) from None


if __name__ == "__main__":
    main()
