"""JSONB codecs for typed snapshots owned by the scenario domain."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from typing import cast
from uuid import UUID

from pydantic import TypeAdapter, ValidationError

from app.prospects.domain.models import PersonaProfile, ResponseStyle
from app.scenarios.domain.conditions import condition_from_data, condition_to_data
from app.scenarios.domain.generation import GenerationMetadata
from app.scenarios.domain.models import (
    AllowedDisclosure,
    DifficultyPreset,
    DifficultySettings,
    FactDependency,
    PublicBrief,
    PublicInformation,
    RequiredProvenance,
    ScenarioFact,
    ScenarioObjection,
    SpinLayer,
)
from app.shared.errors import InvalidInput


def generation_to_data(value: GenerationMetadata | None) -> dict[str, object] | None:
    return asdict(value) if value is not None else None


def generation_from_data(value: object) -> GenerationMetadata | None:
    if value is None:
        return None
    try:
        return TypeAdapter(GenerationMetadata).validate_python(value)
    except ValidationError as error:
        raise InvalidInput("La procedencia persistida del borrador no es válida.") from error


def public_brief_to_data(brief: PublicBrief) -> dict[str, object]:
    return {
        "company_name": brief.company_name,
        "sector": brief.sector,
        "prospect_name": brief.prospect_name,
        "prospect_role": brief.prospect_role,
        "description": brief.description,
        "offered_product": brief.offered_product,
        "website": brief.website,
        "employee_count": brief.employee_count,
        "country": brief.country,
        "public_information": [
            {"key": item.key, "statement": item.statement, "source_url": item.source_url}
            for item in brief.public_information
        ],
        "context": list(brief.context),
    }


def public_brief_from_data(value: object) -> PublicBrief:
    data = _mapping(value, "brief público")
    information = tuple(
        PublicInformation(
            _string(item, "key"),
            _string(item, "statement"),
            _optional_string(item, "source_url"),
        )
        for item in (
            _mapping(raw, "información pública") for raw in _sequence(data, "public_information")
        )
    )
    return PublicBrief(
        company_name=_string(data, "company_name"),
        sector=_string(data, "sector"),
        prospect_name=_string(data, "prospect_name"),
        prospect_role=_string(data, "prospect_role"),
        description=_string(data, "description"),
        offered_product=_string(data, "offered_product"),
        website=_optional_string(data, "website"),
        employee_count=_optional_integer(data, "employee_count"),
        country=_optional_string(data, "country"),
        public_information=information,
        context=tuple(_strings(_sequence(data, "context"), "contexto")),
    )


def persona_to_data(persona: PersonaProfile) -> dict[str, object]:
    return {
        "name": persona.name,
        "personality": persona.personality,
        "response_style": persona.response_style.value,
        "initial_patience": persona.initial_patience,
        "skepticism": persona.skepticism,
        "verbosity": persona.verbosity,
        "pitch_sensitivity": persona.pitch_sensitivity,
        "interruption_tolerance": persona.interruption_tolerance,
        "technical_level": persona.technical_level,
        "economic_focus": persona.economic_focus,
        "resistance": persona.resistance,
    }


def persona_from_data(value: object) -> PersonaProfile:
    data = _mapping(value, "persona")
    try:
        style = ResponseStyle(_string(data, "response_style"))
    except ValueError as error:
        raise InvalidInput("El estilo persistido de la persona no es válido.") from error
    return PersonaProfile(
        name=_string(data, "name"),
        personality=_string(data, "personality"),
        response_style=style,
        initial_patience=_integer(data, "initial_patience"),
        skepticism=_integer(data, "skepticism"),
        verbosity=_integer(data, "verbosity"),
        pitch_sensitivity=_integer(data, "pitch_sensitivity"),
        interruption_tolerance=_integer(data, "interruption_tolerance"),
        technical_level=_integer(data, "technical_level"),
        economic_focus=_integer(data, "economic_focus"),
        resistance=_integer(data, "resistance"),
    )


def difficulty_to_data(difficulty: DifficultySettings) -> dict[str, object]:
    return {
        "preset": difficulty.preset.value,
        "public_information_level": difficulty.public_information_level,
        "initial_patience": difficulty.initial_patience,
        "time_limit_seconds": difficulty.time_limit_seconds,
        "resistance": difficulty.resistance,
        "required_discovery_depth": difficulty.required_discovery_depth,
        "maximum_objections": difficulty.maximum_objections,
        "unlock_threshold": difficulty.unlock_threshold,
        "maximum_noise_facts": difficulty.maximum_noise_facts,
        "minimum_unlockable_facts": difficulty.minimum_unlockable_facts,
    }


def difficulty_from_data(value: object) -> DifficultySettings:
    data = _mapping(value, "dificultad")
    try:
        preset = DifficultyPreset(_string(data, "preset"))
    except ValueError as error:
        raise InvalidInput("El preset persistido no es válido.") from error
    return DifficultySettings(
        preset=preset,
        public_information_level=_integer(data, "public_information_level"),
        initial_patience=_integer(data, "initial_patience"),
        time_limit_seconds=_optional_integer(data, "time_limit_seconds"),
        resistance=_integer(data, "resistance"),
        required_discovery_depth=_integer(data, "required_discovery_depth"),
        maximum_objections=_integer(data, "maximum_objections"),
        unlock_threshold=_integer(data, "unlock_threshold"),
        maximum_noise_facts=_integer(data, "maximum_noise_facts"),
        minimum_unlockable_facts=_integer(data, "minimum_unlockable_facts"),
    )


def facts_to_data(facts: tuple[ScenarioFact, ...]) -> list[dict[str, object]]:
    return [
        {
            "id": str(fact.id),
            "key": fact.key,
            "name": fact.name,
            "description": fact.description,
            "spin_layer": fact.spin_layer.value,
            "weight": fact.weight,
            "category": fact.category,
            "is_noise": fact.is_noise,
            "is_public": fact.is_public,
            "unlock_condition": condition_to_data(fact.unlock_condition),
            "allowed_disclosure": fact.allowed_disclosure.value,
            "contradicts_public_fact_key": fact.contradicts_public_fact_key,
        }
        for fact in facts
    ]


def facts_from_data(value: object) -> tuple[ScenarioFact, ...]:
    return tuple(
        ScenarioFact(
            id=_uuid(item, "id"),
            key=_string(item, "key"),
            name=_string(item, "name"),
            description=_string(item, "description"),
            spin_layer=_enum(SpinLayer, item, "spin_layer", "capa SPIN"),
            weight=_integer(item, "weight"),
            category=_string(item, "category"),
            is_noise=_boolean(item, "is_noise"),
            is_public=_boolean(item, "is_public"),
            unlock_condition=condition_from_data(item.get("unlock_condition")),
            allowed_disclosure=_enum(AllowedDisclosure, item, "allowed_disclosure", "divulgación"),
            contradicts_public_fact_key=_optional_string(item, "contradicts_public_fact_key"),
        )
        for item in _mappings(value, "facts")
    )


def dependencies_to_data(
    dependencies: tuple[FactDependency, ...],
) -> list[dict[str, object]]:
    return [
        {
            "fact_key": item.fact_key,
            "prerequisite_fact_key": item.prerequisite_fact_key,
            "required_provenance": item.required_provenance.value,
        }
        for item in dependencies
    ]


def dependencies_from_data(value: object) -> tuple[FactDependency, ...]:
    return tuple(
        FactDependency(
            fact_key=_string(item, "fact_key"),
            prerequisite_fact_key=_string(item, "prerequisite_fact_key"),
            required_provenance=_enum(
                RequiredProvenance,
                item,
                "required_provenance",
                "procedencia requerida",
            ),
        )
        for item in _mappings(value, "dependencias")
    )


def objections_to_data(objections: tuple[ScenarioObjection, ...]) -> list[dict[str, object]]:
    return [
        {
            "id": str(item.id),
            "code": item.code,
            "statement": item.statement,
            "trigger_condition": condition_to_data(item.trigger_condition),
            "resolution_condition": condition_to_data(item.resolution_condition),
            "allowed_responses": list(item.allowed_responses),
            "priority": item.priority,
        }
        for item in objections
    ]


def objections_from_data(value: object) -> tuple[ScenarioObjection, ...]:
    return tuple(
        ScenarioObjection(
            id=_uuid(item, "id"),
            code=_string(item, "code"),
            statement=_string(item, "statement"),
            trigger_condition=condition_from_data(item.get("trigger_condition")),
            resolution_condition=condition_from_data(item.get("resolution_condition")),
            allowed_responses=tuple(
                _strings(_raw_sequence(item, "allowed_responses"), "respuestas permitidas")
            ),
            priority=_integer(item, "priority"),
        )
        for item in _mappings(value, "objeciones")
    )


def _mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise InvalidInput(f"El snapshot persistido de {label} no es válido.")
    return cast(Mapping[str, object], value)


def _sequence(data: Mapping[str, object], key: str) -> Sequence[object]:
    value = data.get(key)
    if not isinstance(value, list):
        raise InvalidInput(f"El campo persistido {key} no es una lista.")
    return cast(Sequence[object], value)


def _raw_sequence(data: Mapping[str, object], key: str) -> Sequence[object]:
    return _sequence(data, key)


def _mappings(value: object, label: str) -> tuple[Mapping[str, object], ...]:
    if not isinstance(value, list):
        raise InvalidInput(f"El snapshot persistido de {label} no es una lista.")
    return tuple(_mapping(item, label) for item in value)


def _string(data: Mapping[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise InvalidInput(f"El campo persistido {key} no es texto.")
    return value


def _optional_string(data: Mapping[str, object], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidInput(f"El campo persistido {key} no es texto.")
    return value


def _integer(data: Mapping[str, object], key: str) -> int:
    value = data.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise InvalidInput(f"El campo persistido {key} no es entero.")
    return value


def _optional_integer(data: Mapping[str, object], key: str) -> int | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise InvalidInput(f"El campo persistido {key} no es entero.")
    return value


def _boolean(data: Mapping[str, object], key: str) -> bool:
    value = data.get(key)
    if not isinstance(value, bool):
        raise InvalidInput(f"El campo persistido {key} no es booleano.")
    return value


def _uuid(data: Mapping[str, object], key: str) -> UUID:
    try:
        return UUID(_string(data, key))
    except ValueError as error:
        raise InvalidInput(f"El campo persistido {key} no es un UUID.") from error


def _enum[T](enum_type: Callable[[str], T], data: Mapping[str, object], key: str, label: str) -> T:
    try:
        return enum_type(_string(data, key))
    except ValueError as error:
        raise InvalidInput(f"El valor persistido de {label} no es válido.") from error


def _strings(values: Sequence[object], label: str) -> list[str]:
    if not all(isinstance(value, str) for value in values):
        raise InvalidInput(f"La lista persistida de {label} no contiene solo texto.")
    return cast(list[str], list(values))
