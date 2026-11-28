"""Explicit synthetic provider smoke. Never invoked by normal test or startup commands."""

import argparse

from app.ai.application.contracts import LLMFailure
from app.bootstrap.ai import AIProviders
from app.bootstrap.async_runtime import run_async
from app.bootstrap.settings import Settings
from app.prospects.domain.models import PersonaProfile, ResponseStyle
from app.scenarios.domain.models import PublicBrief
from app.simulations.domain.models import ProspectContext, ProspectState


async def smoke() -> None:
    settings = Settings()
    if settings.llm_provider != "compatible":
        raise SystemExit(
            "Smoke requiere PEIN_LLM_PROVIDER=compatible, endpoint y modelo explícitos."
        )
    providers = AIProviders(settings)
    try:
        context = ProspectContext(
            PublicBrief(
                "Empresa de prueba",
                "Prueba",
                "Persona de prueba",
                "Responsable",
                "Conversación sintética.",
                "Producto de prueba",
            ),
            PersonaProfile(
                "Prueba", "Prudente", ResponseStyle.CONCISE, 50, 50, 20, 50, 50, 50, 50, 50
            ),
            ProspectState(50, 50, 50, 0, 50),
            (),
            (),
            False,
            1,
        )
        await providers.analyzer.analyze("¿Cómo gestionáis actualmente este proceso?")
        await providers.prospect.respond(context)
        print(
            "PASS: análisis y plan del prospecto válidos; contexto sintético sin datos de usuarios."
        )
    except LLMFailure as error:
        raise SystemExit("FAIL: " + error.code) from None
    finally:
        await providers.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Smoke sintético con consumo del proveedor configurado"
    )
    parser.add_argument("--allow-provider-call", action="store_true")
    if not parser.parse_args().allow_provider_call:
        parser.error("La llamada externa requiere --allow-provider-call.")
    run_async(smoke())


if __name__ == "__main__":
    main()
