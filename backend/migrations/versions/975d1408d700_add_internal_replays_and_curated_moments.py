"""Internal read-only replay snapshots and editorial moments; no source RLS expansion."""

from alembic import op

revision = "975d1408d700"
down_revision = "374546a75919"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        INSERT INTO pein.permissions(code) VALUES
        ('learning.read'), ('learning.publish'), ('learning.propose') ON CONFLICT DO NOTHING
    """)
    op.execute("""
        INSERT INTO pein.role_permissions(role_code,permission_code) VALUES
        ('OrganizationAdmin','learning.read'), ('OrganizationAdmin','learning.publish'),
        ('OrganizationAdmin','learning.propose'), ('SalesManager','learning.read'),
        ('SalesManager','learning.publish'), ('SalesManager','learning.propose'),
        ('Coach','learning.read'), ('Coach','learning.propose'), ('SDR','learning.read')
        ON CONFLICT DO NOTHING
    """)
    op.execute("""
        CREATE TABLE pein.learning_replays (
        id UUID NOT NULL,
        organization_id UUID NOT NULL,
        simulation_id UUID NOT NULL,
        branch_id UUID NOT NULL,
        final_revision INTEGER NOT NULL,
        participant_membership_id UUID NOT NULL,
        title VARCHAR(160) NOT NULL,
        participant_name VARCHAR(200) NOT NULL,
        industry VARCHAR(120) NOT NULL,
        persona VARCHAR(160) NOT NULL,
        product VARCHAR(500) NOT NULL,
        published_by UUID NOT NULL,
        published_at TIMESTAMP WITH TIME ZONE NOT NULL,
        revoked_at TIMESTAMP WITH TIME ZONE,
        payload JSONB NOT NULL,
        CONSTRAINT pk_learning_replays PRIMARY KEY (id),
        CONSTRAINT uq_learning_replays_tenant UNIQUE (organization_id, id),
        CONSTRAINT uq_learning_replays_source UNIQUE (organization_id, simulation_id, id),
        CONSTRAINT fk_learning_replays_organization_id_simulation_branches FOREIGN
        KEY(organization_id, simulation_id, branch_id) REFERENCES pein.simulation_branches
        (organization_id, simulation_id, id) ON DELETE CASCADE,
        CONSTRAINT fk_learning_replays_organization_id_organization_memberships FOREIGN
        KEY(organization_id, participant_membership_id) REFERENCES pein.organization_memberships
        (organization_id, id),
        CONSTRAINT fk_learning_replays_published_by_users FOREIGN KEY(published_by) REFERENCES
        pein.users (id),
        CONSTRAINT ck_learning_replays_content CHECK (final_revision > 0 AND char_length(title)
        BETWEEN 1 AND 160),
        CONSTRAINT ck_learning_replays_payload_object CHECK (jsonb_typeof(payload) = 'object'),
        CONSTRAINT ck_learning_replays_revoked_after_publish CHECK (revoked_at IS NULL OR
        revoked_at >= published_at)
        )
    """)
    op.execute("""
        CREATE INDEX ix_learning_replay_catalog ON pein.learning_replays (organization_id,
        published_at, id)
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_learning_replay_active ON pein.learning_replays (organization_id,
        simulation_id) WHERE revoked_at IS NULL
    """)
    op.execute("""
        CREATE TABLE pein.learning_moments (
        id UUID NOT NULL,
        organization_id UUID NOT NULL,
        replay_id UUID NOT NULL,
        simulation_id UUID NOT NULL,
        turn_branch_id UUID NOT NULL,
        turn_id UUID NOT NULL,
        quote TEXT NOT NULL,
        title VARCHAR(160) NOT NULL,
        explanation VARCHAR(1000) NOT NULL,
        spin VARCHAR(20),
        objection VARCHAR(80),
        industry VARCHAR(120) NOT NULL,
        persona VARCHAR(160) NOT NULL,
        product VARCHAR(500) NOT NULL,
        status VARCHAR(20) NOT NULL,
        revision INTEGER NOT NULL,
        created_by UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE NOT NULL,
        confirmed_by UUID,
        confirmed_at TIMESTAMP WITH TIME ZONE,
        CONSTRAINT pk_learning_moments PRIMARY KEY (id),
        CONSTRAINT fk_learning_moments_organization_id_learning_replays FOREIGN
        KEY(organization_id, simulation_id, replay_id) REFERENCES pein.learning_replays
        (organization_id, simulation_id, id) ON DELETE CASCADE,
        CONSTRAINT fk_learning_moments_organization_id_simulation_turns FOREIGN
        KEY(organization_id, simulation_id, turn_branch_id, turn_id) REFERENCES
        pein.simulation_turns (organization_id, simulation_id, branch_id, id) ON DELETE CASCADE,
        CONSTRAINT fk_learning_moments_created_by_users FOREIGN KEY(created_by) REFERENCES
        pein.users (id),
        CONSTRAINT fk_learning_moments_confirmed_by_users FOREIGN KEY(confirmed_by) REFERENCES
        pein.users (id),
        CONSTRAINT ck_learning_moments_status CHECK (status IN
        ('PROPOSED','PUBLISHED','WITHDRAWN') AND revision > 0),
        CONSTRAINT ck_learning_moments_text_bounds CHECK (char_length(title) BETWEEN 1 AND 160
        AND char_length(explanation) BETWEEN 1 AND 1000 AND char_length(quote) BETWEEN 1 AND
        2000),
        CONSTRAINT ck_learning_moments_spin CHECK (spin IS NULL OR spin IN
        ('SITUATION','PROBLEM','IMPLICATION','NEED_PAYOFF')),
        CONSTRAINT ck_learning_moments_confirmation CHECK (status <> 'PUBLISHED' OR
        (confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL))
        )
    """)
    op.execute("""
        CREATE INDEX ix_learning_moments_catalog ON pein.learning_moments (organization_id,
        status, created_at, id)
    """)
    op.execute("""
        CREATE INDEX ix_learning_moments_replay ON pein.learning_moments (organization_id,
        simulation_id, replay_id)
    """)
    op.execute("""
        CREATE INDEX ix_learning_moments_turn ON pein.learning_moments (organization_id,
        simulation_id, turn_branch_id, turn_id)
    """)
    op.execute("""
        ALTER TABLE pein.learning_replays ENABLE ROW LEVEL SECURITY
    """)
    op.execute("""
        ALTER TABLE pein.learning_replays FORCE ROW LEVEL SECURITY
    """)
    op.execute("""
        REVOKE ALL ON pein.learning_replays FROM PUBLIC, anon, authenticated, service_role
    """)
    op.execute("""
        GRANT SELECT, INSERT ON pein.learning_replays TO pein_runtime
    """)
    op.execute("""
        ALTER TABLE pein.learning_moments ENABLE ROW LEVEL SECURITY
    """)
    op.execute("""
        ALTER TABLE pein.learning_moments FORCE ROW LEVEL SECURITY
    """)
    op.execute("""
        REVOKE ALL ON pein.learning_moments FROM PUBLIC, anon, authenticated, service_role
    """)
    op.execute("""
        GRANT SELECT, INSERT ON pein.learning_moments TO pein_runtime
    """)
    op.execute("""
        CREATE POLICY learning_replays_read ON pein.learning_replays FOR SELECT TO pein_runtime
        USING
        ((learning_replays.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_replays.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager','Coach','SDR'))) AND
        (revoked_at IS NULL OR
        (learning_replays.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_replays.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager')))))
    """)
    op.execute("""
        CREATE POLICY learning_replays_insert ON pein.learning_replays FOR INSERT TO
        pein_runtime WITH CHECK
        (learning_replays.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_replays.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager')))
    """)
    op.execute("""
        CREATE POLICY learning_replays_revoke ON pein.learning_replays FOR UPDATE TO
        pein_runtime USING
        (learning_replays.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_replays.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager'))) WITH CHECK
        (learning_replays.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_replays.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager')))
    """)
    op.execute("""
        GRANT UPDATE (revoked_at) ON pein.learning_replays TO pein_runtime
    """)
    op.execute("""
        CREATE POLICY learning_moments_read ON pein.learning_moments FOR SELECT TO pein_runtime
        USING
        ((learning_moments.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_moments.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager','Coach','SDR'))) AND
        (EXISTS (SELECT 1 FROM pein.learning_replays s WHERE
        s.organization_id=learning_moments.organization_id AND s.id=learning_moments.replay_id
        AND s.revoked_at IS NULL)) AND (status='PUBLISHED' OR
        (learning_moments.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_moments.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager'))) OR
        created_by=nullif(current_setting('app.user_id',true),'')::uuid))
    """)
    op.execute("""
        CREATE POLICY learning_moments_insert ON pein.learning_moments FOR INSERT TO
        pein_runtime WITH CHECK
        ((learning_moments.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_moments.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager','Coach'))) AND
        (EXISTS (SELECT 1 FROM pein.learning_replays s WHERE
        s.organization_id=learning_moments.organization_id AND s.id=learning_moments.replay_id
        AND s.revoked_at IS NULL)) AND
        created_by=nullif(current_setting('app.user_id',true),'')::uuid AND ((status='PROPOSED'
        AND confirmed_by IS NULL AND confirmed_at IS NULL) OR (status='PUBLISHED' AND
        (learning_moments.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_moments.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager'))) AND
        confirmed_by=nullif(current_setting('app.user_id',true),'')::uuid)))
    """)
    op.execute("""
        CREATE POLICY learning_moments_moderate ON pein.learning_moments FOR UPDATE TO
        pein_runtime USING
        ((learning_moments.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_moments.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager'))) AND (EXISTS
        (SELECT 1 FROM pein.learning_replays s WHERE
        s.organization_id=learning_moments.organization_id AND s.id=learning_moments.replay_id
        AND s.revoked_at IS NULL))) WITH CHECK
        ((learning_moments.organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
        AND EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=learning_moments.organization_id
        AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND m.active AND r.role_code IN ('OrganizationAdmin','SalesManager'))) AND (EXISTS
        (SELECT 1 FROM pein.learning_replays s WHERE
        s.organization_id=learning_moments.organization_id AND s.id=learning_moments.replay_id
        AND s.revoked_at IS NULL)))
    """)
    op.execute("""
        GRANT UPDATE (status, revision, confirmed_by, confirmed_at) ON pein.learning_moments TO
        pein_runtime
    """)
    op.execute("""
        CREATE FUNCTION pein.guard_learning_replay() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path=pein,pg_temp AS $$
        DECLARE t jsonb; ref jsonb;
        BEGIN
        IF TG_OP='UPDATE' THEN
        IF OLD.revoked_at IS NOT NULL AND NEW.revoked_at IS DISTINCT FROM OLD.revoked_at THEN
        RAISE EXCEPTION 'a revoked replay cannot be reactivated' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pein.simulations s
        WHERE s.organization_id=NEW.organization_id AND s.id=NEW.simulation_id
        AND s.active_branch_id=NEW.branch_id AND s.revision=NEW.final_revision AND
        s.status='ENDED'
        AND s.coach_intervention_id IS NULL AND
        s.participant_membership_id=NEW.participant_membership_id)
        THEN RAISE EXCEPTION 'replay must match a closed source' USING ERRCODE='23514'; END IF;
        IF NOT EXISTS (SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles
        r
        ON r.organization_id=m.organization_id AND r.membership_id=m.id
        WHERE m.organization_id=NEW.organization_id AND m.id=NEW.participant_membership_id AND
        m.active
        AND r.role_code IN ('OrganizationAdmin','SalesManager','Coach','SDR'))
        THEN RAISE EXCEPTION 'candidate calls cannot be shared' USING ERRCODE='23514'; END IF;
        IF (NEW.payload->'report'->>'simulation_id')::uuid IS DISTINCT FROM NEW.simulation_id
        OR (NEW.payload->'report'->>'organization_id')::uuid IS DISTINCT FROM
        NEW.organization_id
        OR (NEW.payload->'report'->>'branch_id')::uuid IS DISTINCT FROM NEW.branch_id
        THEN RAISE EXCEPTION 'replay projection scope mismatch' USING ERRCODE='23514'; END IF;
        FOR t IN SELECT value FROM jsonb_array_elements(NEW.payload->'report'->'turns') LOOP
        SELECT value INTO ref FROM jsonb_array_elements(NEW.payload->'turns')
        WHERE value->>'id'=t->>'id';
        IF ref IS NULL OR NOT EXISTS (SELECT 1 FROM pein.simulation_turns st
        WHERE st.organization_id=NEW.organization_id AND st.simulation_id=NEW.simulation_id
        AND st.branch_id=(ref->>'branch_id')::uuid AND st.id=(t->>'id')::uuid
        AND st.text=t->>'text' AND st.speaker=t->>'speaker') THEN
        RAISE EXCEPTION 'replay must reference confirmed turns' USING ERRCODE='23514';
        END IF;
        END LOOP;
        RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER learning_replay_guard BEFORE INSERT OR UPDATE ON pein.learning_replays
        FOR EACH ROW EXECUTE FUNCTION pein.guard_learning_replay()
    """)
    op.execute("""
        CREATE FUNCTION pein.guard_learning_moment() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path=pein,pg_temp AS $$
        DECLARE source pein.learning_replays%ROWTYPE;
        BEGIN
        IF TG_OP='UPDATE' THEN
        IF OLD.status='WITHDRAWN' OR NEW.status='PROPOSED' OR NEW.revision<>OLD.revision+1 THEN
        RAISE EXCEPTION 'invalid moment transition' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
        END IF;
        SELECT * INTO source FROM pein.learning_replays
        WHERE organization_id=NEW.organization_id AND id=NEW.replay_id AND revoked_at IS NULL;
        IF source.id IS NULL OR NEW.simulation_id<>source.simulation_id
        OR NEW.industry<>source.industry OR NEW.persona<>source.persona OR
        NEW.product<>source.product
        OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(source.payload->'report'->'turns') t
        WHERE t->>'id'=NEW.turn_id::text AND t->>'speaker'='SDR' AND t->>'text'=NEW.quote)
        OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(source.payload->'turns') t
        WHERE t->>'id'=NEW.turn_id::text AND t->>'branch_id'=NEW.turn_branch_id::text)
        OR (NEW.objection IS NOT NULL AND NOT (source.payload->'objections' ? NEW.objection))
        THEN RAISE EXCEPTION 'moment must reference the shared route' USING ERRCODE='23514'; END
        IF;
        RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER learning_moment_guard BEFORE INSERT OR UPDATE ON pein.learning_moments
        FOR EACH ROW EXECUTE FUNCTION pein.guard_learning_moment()
    """)


def downgrade() -> None:
    op.execute("DELETE FROM pein.role_permissions WHERE permission_code LIKE 'learning.%'")
    op.execute("DELETE FROM pein.permissions WHERE code LIKE 'learning.%'")
    op.drop_table("learning_moments", schema="pein")
    op.drop_table("learning_replays", schema="pein")
    op.execute("DROP FUNCTION pein.guard_learning_moment()")
    op.execute("DROP FUNCTION pein.guard_learning_replay()")
