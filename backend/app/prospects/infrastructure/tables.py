from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
)

from app.shared.persistence.metadata import metadata

prospect_personas = Table(
    "prospect_personas",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, ForeignKey("pein.organizations.id"), nullable=False),
    Column("name", String(120), nullable=False),
    Column("personality", Text, nullable=False),
    Column("response_style", String(30), nullable=False),
    Column("initial_patience", Integer, nullable=False),
    Column("skepticism", Integer, nullable=False),
    Column("verbosity", Integer, nullable=False),
    Column("pitch_sensitivity", Integer, nullable=False),
    Column("interruption_tolerance", Integer, nullable=False),
    Column("technical_level", Integer, nullable=False),
    Column("economic_focus", Integer, nullable=False),
    Column("resistance", Integer, nullable=False),
    Column("created_by", Uuid, ForeignKey("pein.users.id"), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("archived_at", DateTime(timezone=True)),
    UniqueConstraint("organization_id", "id", name="uq_prospect_personas_organization_id"),
    CheckConstraint(
        "response_style IN ('CONCISE', 'CONVERSATIONAL', 'ANALYTICAL', 'DIRECT')",
        name="response_style",
    ),
    CheckConstraint(
        "initial_patience BETWEEN 0 AND 100 AND skepticism BETWEEN 0 AND 100 "
        "AND verbosity BETWEEN 0 AND 100 AND pitch_sensitivity BETWEEN 0 AND 100 "
        "AND interruption_tolerance BETWEEN 0 AND 100 AND technical_level BETWEEN 0 AND 100 "
        "AND economic_focus BETWEEN 0 AND 100 AND resistance BETWEEN 0 AND 100",
        name="trait_ranges",
    ),
)

Index(
    "ix_personas_organization_archived",
    prospect_personas.c.organization_id,
    prospect_personas.c.archived_at,
)
Index("ix_personas_created_by", prospect_personas.c.created_by)
