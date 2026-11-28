from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.prospects.domain.models import PersonaProfile, ResponseStyle
from app.scenarios.domain.conditions import (
    AllCondition,
    AlwaysCondition,
    AnyCondition,
    ComparisonOperator,
    ErrorAbsentCondition,
    FactCondition,
    FactKnowledge,
    ObjectionResolvedCondition,
    ProspectMetric,
    RelevantQuestionCondition,
    StateCondition,
    condition_from_data,
    condition_to_data,
)
from app.scenarios.domain.models import (
    AllowedDisclosure,
    DifficultyPreset,
    DifficultySettings,
    FactDependency,
    PublicBrief,
    PublicInformation,
    RequiredProvenance,
    Scenario,
    ScenarioFact,
    ScenarioObjection,
    ScenarioOverview,
    ScenarioStatus,
    ScenarioVersion,
    SpinLayer,
    starter_draft,
)
from app.scenarios.infrastructure.serialization import (
    dependencies_from_data,
    dependencies_to_data,
    difficulty_from_data,
    difficulty_to_data,
    facts_from_data,
    facts_to_data,
    objections_from_data,
    objections_to_data,
    persona_from_data,
    persona_to_data,
    public_brief_from_data,
    public_brief_to_data,
)
from app.shared.errors import InvalidInput

NOW = datetime(2026, 9, 16, 10, 0, tzinfo=UTC)


def persona() -> PersonaProfile:
    return PersonaProfile(
        name="Responsable de operaciones",
        personality="Pragmática, cauta y orientada a datos.",
        response_style=ResponseStyle.ANALYTICAL,
        initial_patience=60,
        skepticism=65,
        verbosity=35,
        pitch_sensitivity=70,
        interruption_tolerance=30,
        technical_level=55,
        economic_focus=80,
        resistance=50,
    )


def brief() -> PublicBrief:
    return PublicBrief(
        company_name="Acme Industrial",
        sector="Industria",
        prospect_name="Ana Ruiz",
        prospect_role="Directora de operaciones",
        description="Fabricante europeo en fase de expansión.",
        offered_product="Programa de formación comercial",
        website="https://example.test",
        employee_count=240,
        country="España",
        public_information=(
            PublicInformation(
                "certification_current",
                "La web afirma que la certificación está vigente.",
                "https://example.test/compliance",
            ),
        ),
        context=("Primera llamada tras una recomendación.",),
    )


def facts() -> tuple[ScenarioFact, ...]:
    return (
        ScenarioFact(
            id=uuid4(),
            key="public_certification",
            name="Certificación publicada",
            description="La web indica que la certificación sigue vigente.",
            spin_layer=SpinLayer.SITUATION,
            weight=0,
            category="compliance",
            is_noise=False,
            is_public=True,
            unlock_condition=AlwaysCondition(),
            allowed_disclosure=AllowedDisclosure.PUBLIC,
        ),
        ScenarioFact(
            id=uuid4(),
            key="expired_certification",
            name="Certificación caducada",
            description="La certificación caducó hace dos meses.",
            spin_layer=SpinLayer.PROBLEM,
            weight=8,
            category="compliance",
            is_noise=False,
            is_public=False,
            unlock_condition=RelevantQuestionCondition("expired_certification"),
            allowed_disclosure=AllowedDisclosure.ANSWER_WHEN_ELIGIBLE,
            contradicts_public_fact_key="public_certification",
        ),
        ScenarioFact(
            id=uuid4(),
            key="lost_contract",
            name="Contrato perdido",
            description="La empresa perdió una oportunidad de 180.000 euros.",
            spin_layer=SpinLayer.IMPLICATION,
            weight=12,
            category="economic",
            is_noise=False,
            is_public=False,
            unlock_condition=AllCondition(
                (
                    FactCondition("expired_certification", FactKnowledge.DISCOVERED),
                    StateCondition(ProspectMetric.TRUST, ComparisonOperator.AT_LEAST, 55),
                )
            ),
            allowed_disclosure=AllowedDisclosure.ANSWER_WHEN_ELIGIBLE,
        ),
        ScenarioFact(
            id=uuid4(),
            key="office_move",
            name="Cambio de oficina",
            description="El equipo cambió de oficina recientemente.",
            spin_layer=SpinLayer.SITUATION,
            weight=0,
            category="background",
            is_noise=True,
            is_public=False,
            unlock_condition=AlwaysCondition(),
            allowed_disclosure=AllowedDisclosure.MAY_VOLUNTEER_WHEN_ELIGIBLE,
        ),
    )


def objections() -> tuple[ScenarioObjection, ...]:
    return (
        ScenarioObjection(
            id=uuid4(),
            code="send_email",
            statement="Envíame la información por correo.",
            trigger_condition=StateCondition(
                ProspectMetric.PATIENCE, ComparisonOperator.AT_MOST, 45
            ),
            resolution_condition=AllCondition(
                (
                    RelevantQuestionCondition("expired_certification"),
                    ErrorAbsentCondition("premature_pitch"),
                )
            ),
            allowed_responses=(
                "Pedir permiso para formular una pregunta breve.",
                "Acordar el contenido y siguiente paso del correo.",
            ),
            priority=70,
        ),
    )


def version(**changes: object) -> ScenarioVersion:
    values: dict[str, object] = {
        "id": uuid4(),
        "organization_id": uuid4(),
        "scenario_id": uuid4(),
        "number": 1,
        "public_brief": brief(),
        "persona": persona(),
        "persona_source_id": uuid4(),
        "difficulty": DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
        "facts": facts(),
        "dependencies": (
            FactDependency("lost_contract", "expired_certification", RequiredProvenance.DISCOVERED),
        ),
        "objections": objections(),
        "published_by": uuid4(),
        "published_at": NOW,
    }
    values.update(changes)
    return ScenarioVersion(**values)  # type: ignore[arg-type]


def test_complete_scenario_version_is_sealed_with_a_canonical_hash() -> None:
    sealed = version()
    assert len(sealed.content_hash) == 64
    assert sealed.schema_version == 1
    implication = next(item for item in sealed.facts if item.key == "lost_contract")
    assert implication.spin_layer is SpinLayer.IMPLICATION


def test_hash_is_stable_for_equivalent_content_order() -> None:
    original = version()
    reordered = replace(
        original,
        id=uuid4(),
        published_by=uuid4(),
        published_at=datetime(2026, 9, 17, tzinfo=UTC),
        facts=tuple(reversed(original.facts)),
    )
    assert reordered.content_hash == original.content_hash


def test_hash_changes_when_sealed_truth_changes() -> None:
    original = version()
    changed = replace(
        original,
        facts=tuple(
            replace(fact, weight=13) if fact.key == "lost_contract" else fact
            for fact in original.facts
        ),
    )
    assert changed.content_hash != original.content_hash


def test_published_version_and_nested_values_are_immutable() -> None:
    sealed = version()
    with pytest.raises(FrozenInstanceError):
        sealed.number = 2  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        sealed.persona.resistance = 20  # type: ignore[misc]


@pytest.mark.parametrize(
    "preset", [DifficultyPreset.EASY, DifficultyPreset.MEDIUM, DifficultyPreset.HARD]
)
def test_presets_resolve_to_effective_parameters(preset: DifficultyPreset) -> None:
    settings = DifficultySettings.from_preset(preset)
    assert settings.preset is preset
    assert settings.public_information_level in {30, 55, 80}
    assert settings.resistance in {25, 50, 80}


def test_custom_difficulty_requires_explicit_parameters() -> None:
    with pytest.raises(InvalidInput, match="parámetros explícitos"):
        DifficultySettings.from_preset(DifficultyPreset.CUSTOM)


@pytest.mark.parametrize("seconds", [1, 179, 301, 601])
def test_time_pressure_only_accepts_supported_limits(seconds: int) -> None:
    with pytest.raises(InvalidInput, match="3, 5 o 10"):
        replace(DifficultySettings.from_preset(DifficultyPreset.EASY), time_limit_seconds=seconds)


def test_public_fact_must_be_visible_and_scoreless() -> None:
    with pytest.raises(InvalidInput, match="fact público"):
        replace(facts()[0], weight=1)


def test_noise_fact_cannot_score() -> None:
    with pytest.raises(InvalidInput, match="ruido"):
        replace(facts()[3], weight=1)


def test_private_scoring_fact_must_have_positive_weight() -> None:
    with pytest.raises(InvalidInput, match="peso positivo"):
        replace(facts()[1], weight=0)


def test_fact_keys_must_be_unique_inside_a_version() -> None:
    items = facts()
    with pytest.raises(InvalidInput, match="claves e identificadores únicos"):
        version(facts=items + (replace(items[1], id=uuid4()),))


def test_dependency_must_reference_same_version() -> None:
    with pytest.raises(InvalidInput, match="fact inexistente"):
        version(
            dependencies=(
                FactDependency("lost_contract", "foreign_fact", RequiredProvenance.REVEALED),
            )
        )


def test_dependency_cannot_reference_itself() -> None:
    with pytest.raises(InvalidInput, match="sí mismo"):
        FactDependency("lost_contract", "lost_contract", RequiredProvenance.DISCOVERED)


def test_dependency_graph_rejects_cycles() -> None:
    with pytest.raises(InvalidInput, match="ciclo"):
        version(
            dependencies=(
                FactDependency(
                    "lost_contract", "expired_certification", RequiredProvenance.DISCOVERED
                ),
                FactDependency(
                    "expired_certification", "lost_contract", RequiredProvenance.REVEALED
                ),
            )
        )


def test_difficulty_requires_real_graph_depth() -> None:
    difficulty = replace(
        DifficultySettings.from_preset(DifficultyPreset.HARD), maximum_objections=2
    )
    with pytest.raises(InvalidInput, match="profundidad"):
        version(difficulty=difficulty)


def test_difficulty_limits_noise_and_objections() -> None:
    restrictive = replace(
        DifficultySettings.from_preset(DifficultyPreset.MEDIUM), maximum_noise_facts=0
    )
    with pytest.raises(InvalidInput, match="ruido"):
        version(difficulty=restrictive)
    restrictive = replace(
        DifficultySettings.from_preset(DifficultyPreset.MEDIUM), maximum_objections=0
    )
    with pytest.raises(InvalidInput, match="objeciones"):
        version(difficulty=restrictive)
    restrictive = replace(
        DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
        minimum_unlockable_facts=4,
    )
    with pytest.raises(InvalidInput, match="facts desbloqueables"):
        version(difficulty=restrictive)


def test_contradiction_targets_a_public_fact() -> None:
    items = facts()
    invalid = replace(items[1], contradicts_public_fact_key="lost_contract")
    with pytest.raises(InvalidInput, match="apuntar a uno público"):
        version(facts=(items[0], invalid, *items[2:]))


def test_condition_references_are_validated_on_publication() -> None:
    items = facts()
    invalid = replace(items[1], unlock_condition=RelevantQuestionCondition("unknown"))
    with pytest.raises(InvalidInput, match="fact inexistente unknown"):
        version(facts=(items[0], invalid, *items[2:]))


def test_objection_cannot_depend_on_its_own_resolution() -> None:
    objection = replace(
        objections()[0],
        resolution_condition=ObjectionResolvedCondition("send_email"),
    )
    with pytest.raises(InvalidInput, match="a sí misma"):
        version(objections=(objection,))


def test_condition_tree_has_a_bounded_depth() -> None:
    condition = AllCondition((AlwaysCondition(), AlwaysCondition()))
    for _ in range(4):
        condition = AllCondition((condition, AlwaysCondition()))
    with pytest.raises(InvalidInput, match="supera los límites"):
        AllCondition((condition, AlwaysCondition()))


def test_all_and_any_conditions_require_two_branches() -> None:
    with pytest.raises(InvalidInput, match="al menos dos"):
        AnyCondition((AlwaysCondition(),))


def test_all_condition_variants_round_trip_as_typed_data() -> None:
    condition = AnyCondition(
        (
            FactCondition("lost_contract", FactKnowledge.REVEALED),
            AllCondition(
                (
                    ObjectionResolvedCondition("send_email"),
                    ErrorAbsentCondition("premature_pitch"),
                )
            ),
        )
    )
    assert condition_from_data(condition_to_data(condition)) == condition


def test_condition_parser_rejects_unknown_executable_shapes() -> None:
    with pytest.raises(InvalidInput, match="no está permitido"):
        condition_from_data({"type": "python", "expression": "__import__('os')"})


def test_persona_traits_are_bounded() -> None:
    with pytest.raises(InvalidInput, match="entre 0 y 100"):
        replace(persona(), skepticism=101)


def test_public_brief_requires_safe_web_urls_and_unique_information() -> None:
    with pytest.raises(InvalidInput, match=r"HTTP\(S\)"):
        replace(brief(), website="javascript:alert(1)")
    duplicate = brief().public_information[0]
    with pytest.raises(InvalidInput, match="deben ser únicas"):
        replace(brief(), public_information=(duplicate, duplicate))


def test_persisted_snapshot_codecs_round_trip() -> None:
    selected_brief = brief()
    selected_persona = persona()
    difficulty = DifficultySettings.from_preset(DifficultyPreset.HARD)
    assert public_brief_from_data(public_brief_to_data(selected_brief)) == selected_brief
    assert persona_from_data(persona_to_data(selected_persona)) == selected_persona
    assert difficulty_from_data(difficulty_to_data(difficulty)) == difficulty


def test_naive_publication_timestamp_is_rejected() -> None:
    with pytest.raises(InvalidInput, match="zona horaria"):
        version(published_at=datetime(2026, 9, 16))


def test_starter_draft_is_publishable_and_status_tracks_versions_and_archive() -> None:
    scenario = Scenario(uuid4(), uuid4(), "Primer escenario", "Objetivo inicial.", uuid4(), NOW)
    draft = starter_draft(scenario, scenario.created_by, NOW)
    assert draft.validation_issues == ()
    published = draft.to_version(1, scenario.created_by, NOW)
    assert published.number == 1
    assert ScenarioOverview(scenario, None, None).status is ScenarioStatus.DRAFT
    assert ScenarioOverview(scenario, 1, NOW).status is ScenarioStatus.PUBLISHED
    assert ScenarioOverview(scenario.archive(NOW), 1, NOW).status is ScenarioStatus.ARCHIVED


def test_draft_reports_graph_validation_without_preventing_an_intermediate_save() -> None:
    scenario = Scenario(uuid4(), uuid4(), "Grafo en edición", "Borrador incompleto.", uuid4(), NOW)
    draft = starter_draft(scenario, scenario.created_by, NOW)
    invalid = replace(
        draft,
        dependencies=(
            FactDependency("need_to_discover", "missing_fact", RequiredProvenance.DISCOVERED),
        ),
    )
    assert invalid.validation_issues == ("Una dependencia referencia un fact inexistente.",)
    with pytest.raises(InvalidInput, match="fact inexistente"):
        invalid.to_version(1, scenario.created_by, NOW)


def test_editable_collection_codecs_round_trip() -> None:
    selected = version()
    assert facts_from_data(facts_to_data(selected.facts)) == selected.facts
    assert (
        dependencies_from_data(dependencies_to_data(selected.dependencies)) == selected.dependencies
    )
    assert objections_from_data(objections_to_data(selected.objections)) == selected.objections
