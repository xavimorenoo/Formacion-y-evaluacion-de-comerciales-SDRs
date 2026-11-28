from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.shared.persistence.metadata import metadata

scenarios = Table(
    "scenarios",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("title", String(160), nullable=False),
    Column("description", Text, nullable=False),
    Column("created_by", Uuid, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("archived_at", DateTime(timezone=True)),
    UniqueConstraint("organization_id", "id", name="uq_scenarios_organization_id"),
    ForeignKeyConstraint(["organization_id"], ["pein.organizations.id"]),
    ForeignKeyConstraint(["created_by"], ["pein.users.id"]),
)

scenario_drafts = Table(
    "scenario_drafts",
    metadata,
    Column("organization_id", Uuid, primary_key=True),
    Column("scenario_id", Uuid, primary_key=True),
    Column("public_brief", JSONB, nullable=False),
    Column("persona_source_id", Uuid),
    Column("persona_snapshot", JSONB, nullable=False),
    Column("difficulty", JSONB, nullable=False),
    Column("facts", JSONB, nullable=False),
    Column("dependencies", JSONB, nullable=False),
    Column("objections", JSONB, nullable=False),
    Column("generation", JSONB(none_as_null=True)),
    Column("revision", Integer, nullable=False),
    Column("updated_by", Uuid, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "scenario_id"],
        ["pein.scenarios.organization_id", "pein.scenarios.id"],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(["updated_by"], ["pein.users.id"]),
    ForeignKeyConstraint(
        ["organization_id", "persona_source_id"],
        ["pein.prospect_personas.organization_id", "pein.prospect_personas.id"],
        ondelete="RESTRICT",
    ),
    CheckConstraint("revision > 0", name="revision_positive"),
    CheckConstraint("jsonb_typeof(public_brief) = 'object'", name="public_brief_object"),
    CheckConstraint("jsonb_typeof(persona_snapshot) = 'object'", name="persona_snapshot_object"),
    CheckConstraint("jsonb_typeof(difficulty) = 'object'", name="difficulty_object"),
    CheckConstraint("jsonb_typeof(facts) = 'array'", name="facts_array"),
    CheckConstraint("jsonb_typeof(dependencies) = 'array'", name="dependencies_array"),
    CheckConstraint("jsonb_typeof(objections) = 'array'", name="objections_array"),
    CheckConstraint(
        "generation IS NULL OR jsonb_typeof(generation) = 'object'", name="generation_object"
    ),
)

scenario_versions = Table(
    "scenario_versions",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("scenario_id", Uuid, nullable=False),
    Column("version_number", Integer, nullable=False),
    Column("public_brief", JSONB, nullable=False),
    Column("persona_source_id", Uuid),
    Column("persona_snapshot", JSONB, nullable=False),
    Column("difficulty", JSONB, nullable=False),
    Column("schema_version", Integer, nullable=False),
    Column("content_hash", String(64), nullable=False),
    Column("sealed", Boolean, nullable=False, server_default="false"),
    Column("published_by", Uuid, nullable=False),
    Column("published_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "scenario_id"],
        ["pein.scenarios.organization_id", "pein.scenarios.id"],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(["published_by"], ["pein.users.id"]),
    ForeignKeyConstraint(
        ["organization_id", "persona_source_id"],
        ["pein.prospect_personas.organization_id", "pein.prospect_personas.id"],
        ondelete="RESTRICT",
    ),
    UniqueConstraint("organization_id", "id", name="uq_scenario_versions_organization_id"),
    UniqueConstraint(
        "organization_id", "scenario_id", "version_number", name="uq_scenario_versions_number"
    ),
    CheckConstraint("version_number > 0", name="version_number_positive"),
    CheckConstraint("schema_version > 0", name="schema_version_positive"),
    CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="content_hash_sha256"),
    CheckConstraint("jsonb_typeof(public_brief) = 'object'", name="public_brief_object"),
    CheckConstraint("jsonb_typeof(persona_snapshot) = 'object'", name="persona_snapshot_object"),
    CheckConstraint("jsonb_typeof(difficulty) = 'object'", name="difficulty_object"),
)

scenario_facts = Table(
    "scenario_facts",
    metadata,
    Column("organization_id", Uuid, primary_key=True),
    Column("scenario_version_id", Uuid, primary_key=True),
    Column("id", Uuid, primary_key=True),
    Column("fact_key", String(80), nullable=False),
    Column("name", String(160), nullable=False),
    Column("description", Text, nullable=False),
    Column("spin_layer", String(30), nullable=False),
    Column("weight", Integer, nullable=False),
    Column("category", String(80), nullable=False),
    Column("is_noise", Boolean, nullable=False),
    Column("is_public", Boolean, nullable=False),
    Column("unlock_condition", JSONB, nullable=False),
    Column("allowed_disclosure", String(40), nullable=False),
    Column("contradicts_fact_id", Uuid),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id"],
        ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id", "contradicts_fact_id"],
        [
            "pein.scenario_facts.organization_id",
            "pein.scenario_facts.scenario_version_id",
            "pein.scenario_facts.id",
        ],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    ),
    UniqueConstraint(
        "organization_id", "scenario_version_id", "fact_key", name="uq_scenario_facts_key"
    ),
    CheckConstraint(
        "spin_layer IN ('SITUATION', 'PROBLEM', 'IMPLICATION', 'NEED_PAYOFF')",
        name="spin_layer",
    ),
    CheckConstraint("weight BETWEEN 0 AND 100", name="weight_range"),
    CheckConstraint("NOT is_noise OR weight = 0", name="noise_has_no_weight"),
    CheckConstraint(
        "allowed_disclosure IN ('PUBLIC', 'ANSWER_WHEN_ELIGIBLE', "
        "'MAY_VOLUNTEER_WHEN_ELIGIBLE', 'NEVER_DURING_CALL')",
        name="allowed_disclosure",
    ),
    CheckConstraint("jsonb_typeof(unlock_condition) = 'object'", name="condition_object"),
)

scenario_fact_dependencies = Table(
    "scenario_fact_dependencies",
    metadata,
    Column("organization_id", Uuid, primary_key=True),
    Column("scenario_version_id", Uuid, primary_key=True),
    Column("fact_id", Uuid, primary_key=True),
    Column("prerequisite_fact_id", Uuid, primary_key=True),
    Column("required_provenance", String(20), nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id", "fact_id"],
        [
            "pein.scenario_facts.organization_id",
            "pein.scenario_facts.scenario_version_id",
            "pein.scenario_facts.id",
        ],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id", "prerequisite_fact_id"],
        [
            "pein.scenario_facts.organization_id",
            "pein.scenario_facts.scenario_version_id",
            "pein.scenario_facts.id",
        ],
        name="fk_scenario_fact_dependencies_prerequisite_scenario_facts",
        ondelete="RESTRICT",
    ),
    CheckConstraint("fact_id <> prerequisite_fact_id", name="not_self_referencing"),
    CheckConstraint(
        "required_provenance IN ('DISCOVERED', 'REVEALED')", name="required_provenance"
    ),
)

scenario_objections = Table(
    "scenario_objections",
    metadata,
    Column("organization_id", Uuid, primary_key=True),
    Column("scenario_version_id", Uuid, primary_key=True),
    Column("id", Uuid, primary_key=True),
    Column("code", String(80), nullable=False),
    Column("statement", Text, nullable=False),
    Column("trigger_condition", JSONB, nullable=False),
    Column("resolution_condition", JSONB, nullable=False),
    Column("allowed_responses", JSONB, nullable=False),
    Column("priority", Integer, nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id"],
        ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
        ondelete="CASCADE",
    ),
    UniqueConstraint(
        "organization_id", "scenario_version_id", "code", name="uq_scenario_objections_code"
    ),
    CheckConstraint("priority BETWEEN 0 AND 100", name="priority_range"),
    CheckConstraint("jsonb_typeof(trigger_condition) = 'object'", name="trigger_object"),
    CheckConstraint("jsonb_typeof(resolution_condition) = 'object'", name="resolution_object"),
    CheckConstraint("jsonb_typeof(allowed_responses) = 'array'", name="responses_array"),
)

Index("ix_scenarios_organization_archived", scenarios.c.organization_id, scenarios.c.archived_at)
Index("ix_scenarios_created_by", scenarios.c.created_by)
Index("ix_scenario_drafts_updated_by", scenario_drafts.c.updated_by)
Index(
    "ix_scenario_drafts_persona_source",
    scenario_drafts.c.organization_id,
    scenario_drafts.c.persona_source_id,
)
Index(
    "ix_scenario_versions_scenario_published",
    scenario_versions.c.organization_id,
    scenario_versions.c.scenario_id,
    scenario_versions.c.published_at,
)
Index(
    "ix_scenario_versions_persona_source",
    scenario_versions.c.organization_id,
    scenario_versions.c.persona_source_id,
)
Index("ix_scenario_versions_published_by", scenario_versions.c.published_by)
Index(
    "ix_scenario_facts_contradiction",
    scenario_facts.c.organization_id,
    scenario_facts.c.scenario_version_id,
    scenario_facts.c.contradicts_fact_id,
)
Index(
    "ix_scenario_dependencies_prerequisite",
    scenario_fact_dependencies.c.organization_id,
    scenario_fact_dependencies.c.scenario_version_id,
    scenario_fact_dependencies.c.prerequisite_fact_id,
)
