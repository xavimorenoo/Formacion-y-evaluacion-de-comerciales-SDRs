"""Authenticated local post-call validation; credentials never enter shell history."""

import argparse
import asyncio
import getpass
import json
from pathlib import Path
from uuid import UUID

import httpx

from app.bootstrap.async_runtime import run_async
from app.bootstrap.settings import Settings


async def demo(organization_id: UUID, simulation_id: UUID, email: str, password: str) -> None:
    settings = Settings()
    if settings.supabase_url != "http://127.0.0.1:15421" or not settings.supabase_publishable_key:
        raise ValueError("This command requires Pein local Auth on port 15421")
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        login = await client.post(
            settings.supabase_url + "/auth/v1/token?grant_type=password",
            headers={"apikey": settings.supabase_publishable_key},
            json={"email": email, "password": password},
        )
        if login.status_code != 200:
            raise ValueError("No se ha podido iniciar sesión con esa cuenta.")
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        url = (
            f"http://127.0.0.1:8000/v1/organizations/{organization_id}/simulations/"
            f"{simulation_id}/evaluation"
        )
        response = await client.post(url, headers=headers)
        if response.status_code != 202:
            raise ValueError(
                f"Evaluación no disponible (HTTP {response.status_code}). "
                "Finaliza la llamada y resuelve el coach."
            )
        for _ in range(30):
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()
            if data["status"] in {"COMPLETED", "FAILED"}:
                break
            await asyncio.sleep(2)
        else:
            print(
                "El trabajo sigue pendiente. Comprueba el worker y repite el comando; "
                "no crea otro trabajo."
            )
            return
        print(f"Estado: {data['status']}; intentos: {data['attempts']}")
        if data["result"] is not None:
            report_path = await asyncio.to_thread(_report_path, simulation_id)
            await asyncio.to_thread(report_path.parent.mkdir, exist_ok=True)
            await asyncio.to_thread(
                report_path.write_text,
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(
                f"Overall: {data['result']['overall']}; "
                f"semántica: {data['result']['semantic']['status']}"
            )
            print(f"Resultado privado local: {report_path}")
        else:
            print(f"Código de error seguro: {data['error_code']}")


def _report_path(simulation_id: UUID) -> Path:
    return Path(__file__).resolve().parents[3] / ".cache" / f"evaluation-{simulation_id}.json"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization-id", type=UUID, required=True)
    parser.add_argument("--simulation-id", type=UUID, required=True)
    arguments = parser.parse_args()
    participant_email = input("Email del participante: ").strip()
    participant_password = getpass.getpass("Contraseña (oculta): ")
    run_async(
        demo(
            arguments.organization_id,
            arguments.simulation_id,
            participant_email,
            participant_password,
        )
    )
