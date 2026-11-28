"""Sealed, tenant-scoped scenario catalog and publication model."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "8c31f4a2d9e7"
down_revision: str | Sequence[str] | None = "0567f5deb904"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _create_tables()
    _seed_permissions()
    _seal_versions()
    _protect_tables()


def _create_tables() -> None:
    op.create_table(
        "prospect_personas",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("personality", sa.Text(), nullable=False),
        sa.Column("response_style", sa.String(length=30), nullable=False),
        sa.Column("initial_patience", sa.Integer(), nullable=False),
        sa.Column("skepticism", sa.Integer(), nullable=False),
        sa.Column("verbosity", sa.Integer(), nullable=False),
        sa.Column("pitch_sensitivity", sa.Integer(), nullable=False),
        sa.Column("interruption_tolerance", sa.Integer(), nullable=False),
        sa.Column("technical_level", sa.Integer(), nullable=False),
        sa.Column("economic_focus", sa.Integer(), nullable=False),
        sa.Column("resistance", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "response_style IN ('CONCISE', 'CONVERSATIONAL', 'ANALYTICAL', 'DIRECT')",
            name=op.f("ck_prospect_personas_response_style"),
        ),
        sa.CheckConstraint(
            "initial_patience BETWEEN 0 AND 100 AND skepticism BETWEEN 0 AND 100 "
            "AND verbosity BETWEEN 0 AND 100 AND pitch_sensitivity BETWEEN 0 AND 100 "
            "AND interruption_tolerance BETWEEN 0 AND 100 AND technical_level BETWEEN 0 AND 100 "
            "AND economic_focus BETWEEN 0 AND 100 AND resistance BETWEEN 0 AND 100",
            name=op.f("ck_prospect_personas_trait_ranges"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["pein.users.id"],
            name=op.f("fk_prospect_personas_created_by_users"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["pein.organizations.id"],
            name=op.f("fk_prospect_personas_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prospect_personas")),
        sa.UniqueConstraint("organization_id", "id", name="uq_prospect_personas_organization_id"),
        schema="pein",
    )
    op.create_index(
        "ix_personas_organization_archived",
        "prospect_personas",
        ["organization_id", "archived_at"],
        schema="pein",
    )
    op.create_index("ix_personas_created_by", "prospect_personas", ["created_by"], schema="pein")
    op.create_table(
        "scenarios",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by"], ["pein.users.id"], name=op.f("fk_scenarios_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["pein.organizations.id"],
            name=op.f("fk_scenarios_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scenarios")),
        sa.UniqueConstraint("organization_id", "id", name="uq_scenarios_organization_id"),
        schema="pein",
    )
    op.create_index(
        "ix_scenarios_organization_archived",
        "scenarios",
        ["organization_id", "archived_at"],
        schema="pein",
    )
    op.create_index("ix_scenarios_created_by", "scenarios", ["created_by"], schema="pein")
    op.create_table(
        "scenario_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("public_brief", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("persona_source_id", sa.Uuid(), nullable=True),
        sa.Column("persona_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("difficulty", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("sealed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("published_by", sa.Uuid(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_scenario_versions_content_hash_sha256"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(difficulty) = 'object'",
            name=op.f("ck_scenario_versions_difficulty_object"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(persona_snapshot) = 'object'",
            name=op.f("ck_scenario_versions_persona_snapshot_object"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(public_brief) = 'object'",
            name=op.f("ck_scenario_versions_public_brief_object"),
        ),
        sa.CheckConstraint(
            "schema_version > 0", name=op.f("ck_scenario_versions_schema_version_positive")
        ),
        sa.CheckConstraint(
            "version_number > 0", name=op.f("ck_scenario_versions_version_number_positive")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "persona_source_id"],
            ["pein.prospect_personas.organization_id", "pein.prospect_personas.id"],
            name=op.f("fk_scenario_versions_organization_id_prospect_personas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_id"],
            ["pein.scenarios.organization_id", "pein.scenarios.id"],
            name=op.f("fk_scenario_versions_organization_id_scenarios"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["published_by"],
            ["pein.users.id"],
            name=op.f("fk_scenario_versions_published_by_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scenario_versions")),
        sa.UniqueConstraint("organization_id", "id", name="uq_scenario_versions_organization_id"),
        sa.UniqueConstraint(
            "organization_id",
            "scenario_id",
            "version_number",
            name="uq_scenario_versions_number",
        ),
        schema="pein",
    )
    op.create_index(
        "ix_scenario_versions_persona_source",
        "scenario_versions",
        ["organization_id", "persona_source_id"],
        schema="pein",
    )
    op.create_index(
        "ix_scenario_versions_scenario_published",
        "scenario_versions",
        ["organization_id", "scenario_id", "published_at"],
        schema="pein",
    )
    op.create_index(
        "ix_scenario_versions_published_by",
        "scenario_versions",
        ["published_by"],
        schema="pein",
    )
    op.create_table(
        "scenario_facts",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_version_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fact_key", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("spin_layer", sa.String(length=30), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("is_noise", sa.Boolean(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("unlock_condition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("allowed_disclosure", sa.String(length=40), nullable=False),
        sa.Column("contradicts_fact_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "allowed_disclosure IN ('PUBLIC', 'ANSWER_WHEN_ELIGIBLE', "
            "'MAY_VOLUNTEER_WHEN_ELIGIBLE', 'NEVER_DURING_CALL')",
            name=op.f("ck_scenario_facts_allowed_disclosure"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(unlock_condition) = 'object'",
            name=op.f("ck_scenario_facts_condition_object"),
        ),
        sa.CheckConstraint(
            "NOT is_noise OR weight = 0", name=op.f("ck_scenario_facts_noise_has_no_weight")
        ),
        sa.CheckConstraint(
            "spin_layer IN ('SITUATION', 'PROBLEM', 'IMPLICATION', 'NEED_PAYOFF')",
            name=op.f("ck_scenario_facts_spin_layer"),
        ),
        sa.CheckConstraint("weight BETWEEN 0 AND 100", name=op.f("ck_scenario_facts_weight_range")),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_version_id"],
            ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
            name=op.f("fk_scenario_facts_organization_id_scenario_versions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_version_id", "contradicts_fact_id"],
            [
                "pein.scenario_facts.organization_id",
                "pein.scenario_facts.scenario_version_id",
                "pein.scenario_facts.id",
            ],
            name=op.f("fk_scenario_facts_organization_id_scenario_facts"),
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.PrimaryKeyConstraint(
            "organization_id", "scenario_version_id", "id", name=op.f("pk_scenario_facts")
        ),
        sa.UniqueConstraint(
            "organization_id", "scenario_version_id", "fact_key", name="uq_scenario_facts_key"
        ),
        schema="pein",
    )
    op.create_index(
        "ix_scenario_facts_contradiction",
        "scenario_facts",
        ["organization_id", "scenario_version_id", "contradicts_fact_id"],
        schema="pein",
    )
    op.create_table(
        "scenario_fact_dependencies",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_version_id", sa.Uuid(), nullable=False),
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column("prerequisite_fact_id", sa.Uuid(), nullable=False),
        sa.Column("required_provenance", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "fact_id <> prerequisite_fact_id",
            name=op.f("ck_scenario_fact_dependencies_not_self_referencing"),
        ),
        sa.CheckConstraint(
            "required_provenance IN ('DISCOVERED', 'REVEALED')",
            name=op.f("ck_scenario_fact_dependencies_required_provenance"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_version_id", "fact_id"],
            [
                "pein.scenario_facts.organization_id",
                "pein.scenario_facts.scenario_version_id",
                "pein.scenario_facts.id",
            ],
            name=op.f("fk_scenario_fact_dependencies_organization_id_scenario_facts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_version_id", "prerequisite_fact_id"],
            [
                "pein.scenario_facts.organization_id",
                "pein.scenario_facts.scenario_version_id",
                "pein.scenario_facts.id",
            ],
            name="fk_scenario_fact_dependencies_prerequisite_scenario_facts",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "organization_id",
            "scenario_version_id",
            "fact_id",
            "prerequisite_fact_id",
            name=op.f("pk_scenario_fact_dependencies"),
        ),
        schema="pein",
    )
    op.create_index(
        "ix_scenario_dependencies_prerequisite",
        "scenario_fact_dependencies",
        ["organization_id", "scenario_version_id", "prerequisite_fact_id"],
        schema="pein",
    )
    op.create_table(
        "scenario_objections",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_version_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("trigger_condition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resolution_condition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("allowed_responses", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(allowed_responses) = 'array'",
            name=op.f("ck_scenario_objections_responses_array"),
        ),
        sa.CheckConstraint(
            "priority BETWEEN 0 AND 100",
            name=op.f("ck_scenario_objections_priority_range"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(resolution_condition) = 'object'",
            name=op.f("ck_scenario_objections_resolution_object"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(trigger_condition) = 'object'",
            name=op.f("ck_scenario_objections_trigger_object"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_version_id"],
            ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
            name=op.f("fk_scenario_objections_organization_id_scenario_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "organization_id", "scenario_version_id", "id", name=op.f("pk_scenario_objections")
        ),
        sa.UniqueConstraint(
            "organization_id",
            "scenario_version_id",
            "code",
            name="uq_scenario_objections_code",
        ),
        schema="pein",
    )


def _seed_permissions() -> None:
    op.execute("""
        INSERT INTO pein.permissions (code) VALUES
          ('scenario.read'), ('scenario.manage'), ('scenario.publish')
    """)
    op.execute("""
        INSERT INTO pein.role_permissions (role_code, permission_code) VALUES
          ('OrganizationAdmin', 'scenario.read'),
          ('OrganizationAdmin', 'scenario.manage'),
          ('OrganizationAdmin', 'scenario.publish'),
          ('SalesManager', 'scenario.read'),
          ('SalesManager', 'scenario.manage'),
          ('SalesManager', 'scenario.publish'),
          ('Coach', 'scenario.read'),
          ('SDR', 'scenario.read')
    """)


def _seal_versions() -> None:
    op.execute("""
        CREATE FUNCTION pein.guard_sealed_scenario_version()
        RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
        BEGIN
          IF OLD.sealed AND NOT (
            current_user <> 'pein_runtime'
            AND current_setting('app.allow_sealed_scenario_cleanup', true) = 'true'
          ) THEN
            RAISE EXCEPTION 'sealed scenario versions are immutable' USING ERRCODE = '55000';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_sealed_scenario_version
        BEFORE UPDATE OR DELETE ON pein.scenario_versions
        FOR EACH ROW EXECUTE FUNCTION pein.guard_sealed_scenario_version()
    """)
    op.execute("""
        CREATE FUNCTION pein.guard_sealed_scenario_child()
        RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
        DECLARE
          target_version uuid;
          version_is_sealed boolean;
        BEGIN
          IF current_user <> 'pein_runtime'
             AND current_setting('app.allow_sealed_scenario_cleanup', true) = 'true' THEN
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
          END IF;
          IF TG_OP = 'DELETE' THEN
            target_version := OLD.scenario_version_id;
          ELSE
            target_version := NEW.scenario_version_id;
          END IF;
          SELECT sealed INTO version_is_sealed
            FROM pein.scenario_versions WHERE id = target_version;
          IF version_is_sealed THEN
            RAISE EXCEPTION 'sealed scenario content is immutable' USING ERRCODE = '55000';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END;
        $$
    """)
    for table in ("scenario_facts", "scenario_fact_dependencies", "scenario_objections"):
        op.execute(f"""CREATE TRIGGER guard_sealed_{table}
            BEFORE INSERT OR UPDATE OR DELETE ON pein.{table}
            FOR EACH ROW EXECUTE FUNCTION pein.guard_sealed_scenario_child()""")
    op.execute("""
        CREATE FUNCTION pein.require_scenario_version_seal()
        RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM pein.scenario_versions
            WHERE id = NEW.id AND sealed = false
          ) THEN
            RAISE EXCEPTION 'scenario version must be sealed before commit' USING ERRCODE = '23514';
          END IF;
          IF EXISTS (
            SELECT 1 FROM pein.scenario_versions
            WHERE id = NEW.id AND sealed = true
          ) AND NOT EXISTS (
            SELECT 1 FROM pein.scenario_facts
            WHERE scenario_version_id = NEW.id
              AND is_public = false AND is_noise = false AND weight > 0
          ) THEN
            RAISE EXCEPTION 'sealed scenario version requires a scoring fact'
              USING ERRCODE = '23514';
          END IF;
          RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER require_scenario_version_seal
        AFTER INSERT OR UPDATE ON pein.scenario_versions
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION pein.require_scenario_version_seal()
    """)


def _protect_tables() -> None:
    tenant = "nullif(current_setting('app.organization_id', true), '')::uuid"
    actor = "nullif(current_setting('app.user_id', true), '')::uuid"
    read = "current_setting('app.can_read_scenarios', true) = 'true'"
    manage = "current_setting('app.can_manage_scenarios', true) = 'true'"
    publish = "current_setting('app.can_publish_scenarios', true) = 'true'"
    tables = (
        "prospect_personas",
        "scenarios",
        "scenario_versions",
        "scenario_facts",
        "scenario_fact_dependencies",
        "scenario_objections",
    )
    for table in tables:
        op.execute(f"ALTER TABLE pein.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE pein.{table} FORCE ROW LEVEL SECURITY")
    op.execute(
        "REVOKE ALL ON pein.prospect_personas, pein.scenarios, pein.scenario_versions, "
        "pein.scenario_facts, pein.scenario_fact_dependencies, pein.scenario_objections "
        "FROM PUBLIC, anon, authenticated, service_role"
    )
    op.execute(
        "GRANT SELECT ON pein.prospect_personas, pein.scenarios, pein.scenario_versions, "
        "pein.scenario_facts, pein.scenario_fact_dependencies, pein.scenario_objections "
        "TO pein_runtime"
    )
    op.execute("GRANT INSERT ON pein.prospect_personas, pein.scenarios TO pein_runtime")
    op.execute(
        "GRANT UPDATE (name, personality, response_style, initial_patience, skepticism, "
        "verbosity, pitch_sensitivity, interruption_tolerance, technical_level, economic_focus, "
        "resistance, archived_at) ON pein.prospect_personas TO pein_runtime"
    )
    op.execute("GRANT UPDATE (title, description, archived_at) ON pein.scenarios TO pein_runtime")
    op.execute("GRANT INSERT ON pein.scenario_versions TO pein_runtime")
    op.execute("GRANT UPDATE (sealed) ON pein.scenario_versions TO pein_runtime")
    op.execute(
        "GRANT INSERT ON pein.scenario_facts, pein.scenario_fact_dependencies, "
        "pein.scenario_objections TO pein_runtime"
    )

    for table in tables:
        op.execute(f"""CREATE POLICY {table}_read ON pein.{table}
            FOR SELECT TO pein_runtime USING (organization_id = {tenant} AND {read})""")
    for table in ("prospect_personas", "scenarios"):
        op.execute(f"""CREATE POLICY {table}_insert ON pein.{table}
            FOR INSERT TO pein_runtime WITH CHECK (
              organization_id = {tenant} AND created_by = {actor} AND {manage})""")
        op.execute(f"""CREATE POLICY {table}_update ON pein.{table}
            FOR UPDATE TO pein_runtime USING (organization_id = {tenant} AND {manage})
            WITH CHECK (organization_id = {tenant} AND {manage})""")
    op.execute(f"""CREATE POLICY scenario_versions_insert ON pein.scenario_versions
        FOR INSERT TO pein_runtime WITH CHECK (
          organization_id = {tenant} AND published_by = {actor} AND NOT sealed AND {publish})""")
    op.execute(f"""CREATE POLICY scenario_versions_update ON pein.scenario_versions
        FOR UPDATE TO pein_runtime USING (
          organization_id = {tenant} AND NOT sealed AND {publish})
        WITH CHECK (organization_id = {tenant} AND {publish})""")
    for table in ("scenario_facts", "scenario_fact_dependencies", "scenario_objections"):
        op.execute(f"""CREATE POLICY {table}_insert ON pein.{table}
            FOR INSERT TO pein_runtime WITH CHECK (organization_id = {tenant} AND {publish})""")


def downgrade() -> None:
    op.drop_table("scenario_objections", schema="pein")
    op.drop_table("scenario_fact_dependencies", schema="pein")
    op.drop_table("scenario_facts", schema="pein")
    op.drop_table("scenario_versions", schema="pein")
    op.drop_table("scenarios", schema="pein")
    op.drop_table("prospect_personas", schema="pein")
    op.execute("DROP FUNCTION pein.require_scenario_version_seal()")
    op.execute("DROP FUNCTION pein.guard_sealed_scenario_child()")
    op.execute("DROP FUNCTION pein.guard_sealed_scenario_version()")
    op.execute("""
        DELETE FROM pein.role_permissions
        WHERE permission_code IN ('scenario.read', 'scenario.manage', 'scenario.publish')
    """)
    op.execute("""
        DELETE FROM pein.permissions
        WHERE code IN ('scenario.read', 'scenario.manage', 'scenario.publish')
    """)
