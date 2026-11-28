"""Offline inspection of the analyzer on synthetic topics, independent of private settings."""

import argparse
import json
from dataclasses import asdict

from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.bootstrap.async_runtime import run_async
from app.simulations.application.conversation_analyzer import HybridConversationAnalyzer
from app.simulations.domain.models import AnalysisContext, FactTopic, ObjectionTopic


async def demo(text: str) -> None:
    context = AnalysisContext(
        fact_topics=(FactTopic("certification", "Certificación"),),
        objections=(
            ObjectionTopic("email", "Envíame un correo", ("¿Qué información necesitas?",)),
        ),
    )
    result = await HybridConversationAnalyzer(
        FakeStructuredLLMAdapter(record_requests=False)
    ).analyze(text, context)
    print(
        json.dumps(
            {"mode": "offline_fake", "analysis": asdict(result)}, ensure_ascii=False, indent=2
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analizador offline con temas sintéticos; sin red ni datos de usuarios"
    )
    parser.add_argument("--text", required=True)
    args = parser.parse_args()
    if not args.text.strip() or len(args.text) > 2000:
        parser.error("El texto debe tener entre 1 y 2000 caracteres.")
    run_async(demo(args.text))


if __name__ == "__main__":
    main()
