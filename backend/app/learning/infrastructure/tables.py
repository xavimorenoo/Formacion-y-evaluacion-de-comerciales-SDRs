from sqlalchemy import (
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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.shared.persistence.metadata import metadata

replays = Table(
    "learning_replays",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("final_revision", Integer, nullable=False),
    Column("participant_membership_id", Uuid, nullable=False),
    Column("title", String(160), nullable=False),
    Column("participant_name", String(200), nullable=False),
    Column("industry", String(120), nullable=False),
    Column("persona", String(160), nullable=False),
    Column("product", String(500), nullable=False),
    Column("published_by", Uuid, nullable=False),
    Column("published_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
    Column("payload", JSONB, nullable=False),
    UniqueConstraint("organization_id", "id", name="uq_learning_replays_tenant"),
    UniqueConstraint("organization_id", "simulation_id", "id", name="uq_learning_replays_source"),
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
        ["organization_id", "participant_membership_id"],
        ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
    ),
    ForeignKeyConstraint(["published_by"], ["pein.users.id"]),
    CheckConstraint("final_revision > 0 AND char_length(title) BETWEEN 1 AND 160", name="content"),
    CheckConstraint("jsonb_typeof(payload) = 'object'", name="payload_object"),
    CheckConstraint(
        "revoked_at IS NULL OR revoked_at >= published_at", name="revoked_after_publish"
    ),
)
Index(
    "uq_learning_replay_active",
    replays.c.organization_id,
    replays.c.simulation_id,
    unique=True,
    postgresql_where=text("revoked_at IS NULL"),
)
Index("ix_learning_replay_catalog", replays.c.organization_id, replays.c.published_at, replays.c.id)

moments = Table(
    "learning_moments",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("replay_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("turn_branch_id", Uuid, nullable=False),
    Column("turn_id", Uuid, nullable=False),
    Column("quote", Text, nullable=False),
    Column("title", String(160), nullable=False),
    Column("explanation", String(1000), nullable=False),
    Column("spin", String(20)),
    Column("objection", String(80)),
    Column("industry", String(120), nullable=False),
    Column("persona", String(160), nullable=False),
    Column("product", String(500), nullable=False),
    Column("status", String(20), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("created_by", Uuid, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("confirmed_by", Uuid),
    Column("confirmed_at", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "replay_id"],
        [
            "pein.learning_replays.organization_id",
            "pein.learning_replays.simulation_id",
            "pein.learning_replays.id",
        ],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "turn_branch_id", "turn_id"],
        [
            "pein.simulation_turns.organization_id",
            "pein.simulation_turns.simulation_id",
            "pein.simulation_turns.branch_id",
            "pein.simulation_turns.id",
        ],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(["created_by"], ["pein.users.id"]),
    ForeignKeyConstraint(["confirmed_by"], ["pein.users.id"]),
    CheckConstraint(
        "status IN ('PROPOSED','PUBLISHED','WITHDRAWN') AND revision > 0", name="status"
    ),
    CheckConstraint(
        "char_length(title) BETWEEN 1 AND 160 AND "
        "char_length(explanation) BETWEEN 1 AND 1000 AND char_length(quote) BETWEEN 1 AND 2000",
        name="text_bounds",
    ),
    CheckConstraint(
        "spin IS NULL OR spin IN ('SITUATION','PROBLEM','IMPLICATION','NEED_PAYOFF')", name="spin"
    ),
    CheckConstraint(
        "status <> 'PUBLISHED' OR (confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL)",
        name="confirmation",
    ),
)
Index(
    "ix_learning_moments_catalog",
    moments.c.organization_id,
    moments.c.status,
    moments.c.created_at,
    moments.c.id,
)
Index(
    "ix_learning_moments_replay",
    moments.c.organization_id,
    moments.c.simulation_id,
    moments.c.replay_id,
)
Index(
    "ix_learning_moments_turn",
    moments.c.organization_id,
    moments.c.simulation_id,
    moments.c.turn_branch_id,
    moments.c.turn_id,
)
