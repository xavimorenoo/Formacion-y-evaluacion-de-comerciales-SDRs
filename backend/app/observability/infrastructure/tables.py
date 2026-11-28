from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Uuid,
)

from app.shared.persistence.metadata import metadata

ai_runs = Table(
    "ai_runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid),
    Column("branch_id", Uuid),
    # Correlation only: a rejected/cancelled command need not have committed a business row.
    Column("command_id", Uuid),
    Column("job_id", Uuid),
    Column("correlation_id", Uuid),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("operation", String(40), nullable=False),
    Column("provider", String(40), nullable=False),
    Column("model", String(200), nullable=False),
    Column("prompt_name", String(100)),
    Column("prompt_version", Integer),
    Column("prompt_hash", String(64)),
    Column("attempt", Integer, nullable=False),
    Column("status", String(40), nullable=False),
    Column("latency_ms", Integer, nullable=False),
    Column("input_tokens", BigInteger),
    Column("output_tokens", BigInteger),
    Column("cost", Float),
    Column("currency", String(3)),
    ForeignKeyConstraint(["organization_id"], ["pein.organizations.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id"],
        ["pein.simulations.organization_id", "pein.simulations.id"],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id"],
        [
            "pein.simulation_branches.organization_id",
            "pein.simulation_branches.simulation_id",
            "pein.simulation_branches.id",
        ],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "job_id"],
        ["pein.evaluation_jobs.organization_id", "pein.evaluation_jobs.id"],
        ondelete="CASCADE",
    ),
    CheckConstraint(
        "operation IN ('prospect_reply','capability_probe','conversation_analysis',"
        "'post_call_evaluation','scenario_generation','speech_to_text','text_to_speech')",
        name="operation",
    ),
    CheckConstraint("attempt BETWEEN 1 AND 3 AND latency_ms >= 0", name="timing"),
    CheckConstraint(
        "(input_tokens IS NULL OR input_tokens >= 0) AND "
        "(output_tokens IS NULL OR output_tokens >= 0) AND "
        "(cost IS NULL OR (cost >= 0 AND cost < 'Infinity'::float8)) AND "
        "(currency IS NULL OR currency ~ '^[A-Z]{3}$')",
        name="usage",
    ),
    CheckConstraint(
        "(operation IN ('speech_to_text','text_to_speech') AND prompt_name IS NULL "
        "AND prompt_version IS NULL AND prompt_hash IS NULL) OR "
        "(operation NOT IN ('speech_to_text','text_to_speech') AND prompt_name IS NOT NULL "
        "AND prompt_version IS NOT NULL AND prompt_version > 0 AND prompt_hash IS NOT NULL "
        "AND prompt_hash ~ '^[0-9a-f]{64}$')",
        name="prompt",
    ),
    CheckConstraint(
        "status IN ('success','authentication','incompatible_provider','transient',"
        "'provider_rejected','output_budget','refusal','incomplete_output','invalid_output',"
        "'timeout','transport','cancelled','unavailable','error')",
        name="status",
    ),
    CheckConstraint(
        "simulation_id IS NOT NULL OR "
        "(branch_id IS NULL AND command_id IS NULL AND job_id IS NULL)",
        name="scope",
    ),
    Index("ix_ai_runs_tenant_time", "organization_id", "created_at", "id"),
    Index("ix_ai_runs_simulation", "organization_id", "simulation_id", "created_at"),
    Index("ix_ai_runs_job", "organization_id", "job_id"),
    Index("ix_ai_runs_retention", "created_at"),
)
