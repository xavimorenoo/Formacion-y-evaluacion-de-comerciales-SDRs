"""Fail closed when a scenario version is invisible to a seal trigger."""

from collections.abc import Sequence

from alembic import op

revision: str = "9b67e2ac41f0"
down_revision: str | Sequence[str] | None = "8c31f4a2d9e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION pein.guard_sealed_scenario_child()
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
          IF version_is_sealed IS NULL THEN
            RAISE EXCEPTION 'scenario version is unavailable for mutation'
              USING ERRCODE = '55000';
          END IF;
          IF version_is_sealed THEN
            RAISE EXCEPTION 'sealed scenario content is immutable' USING ERRCODE = '55000';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION pein.require_scenario_version_seal()
        RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pein.scenario_versions WHERE id = NEW.id
          ) THEN
            RAISE EXCEPTION 'scenario version is unavailable for validation'
              USING ERRCODE = '23514';
          END IF;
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


def downgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION pein.guard_sealed_scenario_child()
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
    op.execute("""
        CREATE OR REPLACE FUNCTION pein.require_scenario_version_seal()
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
