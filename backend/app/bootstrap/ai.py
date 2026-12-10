"""Provider choice and client lifetime live only at the composition boundary."""

import httpx

from app.ai.application.contracts import LLMPort
from app.ai.infrastructure.compatible import OpenAICompatibleLLMAdapter
from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.ai.infrastructure.voice_embeddings import OpenAICompatibleVoiceEmbeddings
from app.bootstrap.settings import Settings
from app.evaluations.application.semantic import SemanticEvaluator
from app.scenarios.infrastructure.generator import LLMScenarioGenerator
from app.shared.telemetry.ai import AIObserver
from app.simulations.application.conversation_analyzer import HybridConversationAnalyzer
from app.simulations.application.live_prospect import VoiceProspectSelector
from app.simulations.application.prospect import LLMProspectAgent


class AIProviders:
    def __init__(self, settings: Settings, observer: AIObserver | None = None) -> None:
        self._client: httpx.AsyncClient | None = None
        self.voice_prospect: VoiceProspectSelector | None = None
        if settings.llm_provider == "compatible" or settings.voice_embeddings_base_url:
            self._client = httpx.AsyncClient(
                trust_env=False, follow_redirects=False, verify=settings.provider_tls()
            )
        if settings.voice_embeddings_base_url and settings.voice_embeddings_model:
            assert self._client is not None
            self.voice_prospect = VoiceProspectSelector(
                OpenAICompatibleVoiceEmbeddings(
                    self._client,
                    settings.voice_embeddings_base_url,
                    settings.voice_embeddings_model,
                )
            )
        provider: LLMPort
        if settings.llm_provider == "compatible":
            assert settings.llm_base_url is not None and settings.llm_model is not None
            assert self._client is not None
            provider = OpenAICompatibleLLMAdapter(
                self._client,
                base_url=settings.llm_base_url,
                model=settings.llm_model,
                api_key=settings.llm_api_key.get_secret_value() if settings.llm_api_key else None,
                max_retries=settings.llm_max_retries,
                concurrency=settings.llm_concurrency,
                token_parameter=settings.llm_token_parameter,
                observer=observer,
            )
            self.prospect = LLMProspectAgent(
                provider,
                mode="compatible",
                timeout_seconds=settings.llm_timeout_seconds,
                max_output_tokens=settings.llm_max_output_tokens,
            )
        else:
            provider = FakeStructuredLLMAdapter(record_requests=False, observer=observer)
            self.prospect = LLMProspectAgent(provider)
        self.analyzer = HybridConversationAnalyzer(
            provider,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
        )
        self.timeout_seconds = settings.llm_timeout_seconds
        self.evaluator = SemanticEvaluator(provider, settings.llm_timeout_seconds)
        self.scenario_generator = LLMScenarioGenerator(provider)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
