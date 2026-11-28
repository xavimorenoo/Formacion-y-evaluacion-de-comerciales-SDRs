import subprocess
from typing import cast
from uuid import UUID, uuid4

import pytest

from app.coaching.domain.models import CoachAction, CoachMode
from tests.local_identity import LocalIdentity, local_sql
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_simulation_integration import identity as identity
from tests.test_team_analytics_integration import member, start

pytestmark = pytest.mark.integration


async def close(practice: Practice, identity: LocalIdentity) -> None:
    current = (await practice.replay()).simulation
    result = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/end",
        headers=identity.headers(practice.token),
        json={"expected_revision": current.revision},
    )
    assert result.status_code == 200, result.text


async def share(practice: Practice, identity: LocalIdentity) -> dict[str, str]:
    response = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/learning/replays",
        headers=identity.headers(practice.token),
        json={
            "id": str(uuid4()),
            "simulation_id": str(practice.simulation_id),
            "title": "Una pregunta que abre descubrimiento",
        },
    )
    assert response.status_code == 201, response.text
    return cast(dict[str, str], response.json())


async def test_shared_projection_proposal_confirmation_filters_and_readonly_scope(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    await practice.turn("prefix")
    await close(practice, identity)
    published = await share(practice, identity)
    base = f"/v1/organizations/{practice.tenant}/learning"
    owner = identity.headers(practice.token)
    sdr, _, _ = await member(identity, practice)
    coach, _, _ = await member(identity, practice, "Coach")
    candidate, _, _ = await member(identity, practice, "Candidate")
    detail = await identity.api.get(
        base + "/replays/" + published["id"], headers=identity.headers(sdr)
    )
    assert detail.status_code == 200, detail.text
    assert detail.headers["cache-control"] == "no-store"
    report = detail.json()["report"]
    assert len(report["turns"]) == 2 and report["timeline"]
    assert not detail.json()["can_propose"]
    assert report["voice_statistics"] is None
    for private in ("snapshots", "lease_token", "eligible_fact_keys", "unlock_condition"):
        assert private not in detail.text
    ordinary = f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}"
    assert (
        await identity.api.get(ordinary + "/report", headers=identity.headers(sdr))
    ).status_code in {403, 404}
    assert (await identity.api.get(ordinary, headers=identity.headers(sdr))).status_code in {
        403,
        404,
    }
    assert (
        await identity.api.get(
            base + "/replays/" + published["id"], headers=identity.headers(candidate)
        )
    ).status_code == 403
    data = {
        "id": str(uuid4()),
        "replay_id": published["id"],
        "turn_id": report["turns"][0]["id"],
        "title": "Escuchar el proceso",
        "explanation": "Pregunta concreta y abierta.",
        "spin": "SITUATION",
    }
    created = await identity.api.post(base + "/moments", headers=identity.headers(coach), json=data)
    assert created.status_code == 201, created.text
    moment = created.json()
    assert moment["status"] == "PROPOSED" and moment["confirmed_by"] is None
    again = await identity.api.post(base + "/moments", headers=identity.headers(coach), json=data)
    assert again.json()["id"] == moment["id"]
    assert (await identity.api.get(base + "/moments", headers=identity.headers(sdr))).json()[
        "total"
    ] == 0
    assert (await identity.api.get(base + "/moments?status=PROPOSED", headers=owner)).json()[
        "total"
    ] == 1
    forbidden = await identity.api.patch(
        base + "/moments/" + moment["id"],
        headers=identity.headers(coach),
        json={"expected_revision": 1, "status": "PUBLISHED"},
    )
    assert forbidden.status_code == 403
    confirmed = await identity.api.patch(
        base + "/moments/" + moment["id"],
        headers=owner,
        json={"expected_revision": 1, "status": "PUBLISHED"},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["revision"] == 2 and confirmed.json()["confirmed_by"] is not None
    stale = await identity.api.patch(
        base + "/moments/" + moment["id"],
        headers=owner,
        json={"expected_revision": 1, "status": "WITHDRAWN"},
    )
    assert stale.status_code == 409
    options = (await identity.api.get(base + "/config", headers=identity.headers(sdr))).json()[
        "options"
    ]
    filters = {
        "spin": "SITUATION",
        "q": "proceso",
        "industry": moment["industry"],
        "persona": moment["persona"],
        "product": moment["product"],
    }
    listed = await identity.api.get(
        base + "/moments", params=filters, headers=identity.headers(sdr)
    )
    assert listed.status_code == 200 and listed.json()["total"] == 1
    assert moment["industry"] in options["industries"]
    assert (await identity.api.get(base + "/moments?spin=IMPLICATION", headers=owner)).json()[
        "total"
    ] == 0
    malicious = {**data, "id": str(uuid4()), "objection": "invented"}
    assert (
        await identity.api.post(base + "/moments", headers=owner, json=malicious)
    ).status_code == 409
    assert (
        await identity.api.post(
            base + "/moments", headers=identity.headers(sdr), json={**data, "id": str(uuid4())}
        )
    ).status_code == 403
    assert (
        await identity.api.post(
            base + "/moments",
            headers=owner,
            json={**data, "id": str(uuid4()), "turn_id": report["turns"][1]["id"]},
        )
    ).status_code == 404


async def test_revoke_is_idempotent_and_hides_moments_and_republication_uses_another_id(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    await practice.turn("prefix")
    await close(practice, identity)
    published = await share(practice, identity)
    base = f"/v1/organizations/{practice.tenant}/learning"
    headers = identity.headers(practice.token)
    turn = (await identity.api.get(base + "/replays/" + published["id"], headers=headers)).json()[
        "report"
    ]["turns"][0]
    moment = await identity.api.post(
        base + "/moments",
        headers=headers,
        json={
            "id": str(uuid4()),
            "replay_id": published["id"],
            "turn_id": turn["id"],
            "title": "Pregunta confirmada",
            "explanation": "Abre el descubrimiento.",
        },
    )
    assert moment.status_code == 201 and moment.json()["status"] == "PUBLISHED"
    viewer, membership, _ = await member(identity, practice)
    viewer_headers = identity.headers(viewer)
    assert (await identity.api.get(base + "/moments", headers=viewer_headers)).json()["total"] == 1
    local_sql(f"UPDATE pein.organization_memberships SET active=false WHERE id='{membership}'")
    assert (
        await identity.api.get(base + "/replays/" + published["id"], headers=viewer_headers)
    ).status_code in {403, 404}
    local_sql(f"UPDATE pein.organization_memberships SET active=true WHERE id='{membership}'")
    for _ in range(2):
        assert (
            await identity.api.post(
                base + "/replays/" + published["id"] + "/revoke", headers=headers
            )
        ).status_code == 200
    assert (
        await identity.api.get(base + "/replays/" + published["id"], headers=viewer_headers)
    ).status_code == 404
    assert (
        await identity.api.get(base + "/replays/" + published["id"], headers=headers)
    ).status_code == 404
    assert (await identity.api.get(base + "/moments", headers=viewer_headers)).json()["total"] == 0
    replacement = await share(practice, identity)
    assert replacement["id"] != published["id"]
    resurrect = await identity.api.post(
        base + "/replays",
        headers=headers,
        json={
            "id": published["id"],
            "simulation_id": str(practice.simulation_id),
            "title": published["title"],
        },
    )
    assert resurrect.status_code == 409
    outsider, _ = await identity.account()
    assert (
        await identity.api.get(
            base + "/replays/" + replacement["id"], headers=identity.headers(outsider)
        )
    ).status_code in {403, 404}


async def test_moments_bind_effective_ancestor_turns_and_reject_discarded_branches(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    await practice.turn("prefix")
    inherited = (await practice.replay()).turns[0]
    await practice.turn("error")
    discarded = (await practice.replay()).turns[-2]
    await practice.action(CoachAction.REWIND)
    await practice.turn("next")
    await practice.action(CoachAction.MODE, CoachMode.OFF)
    await close(practice, identity)
    published = await share(practice, identity)
    assert UUID(published["branch_id"]) != inherited.branch_id
    base = f"/v1/organizations/{practice.tenant}/learning"
    body = {
        "id": str(uuid4()),
        "replay_id": published["id"],
        "turn_id": str(inherited.id),
        "title": "Antes del reintento",
        "explanation": "Conserva su rama de origen.",
    }
    created = await identity.api.post(
        base + "/moments", headers=identity.headers(practice.token), json=body
    )
    assert created.status_code == 201, created.text
    assert created.json()["turn_branch_id"] == str(inherited.branch_id)
    invalid = await identity.api.post(
        base + "/moments",
        headers=identity.headers(practice.token),
        json={**body, "id": str(uuid4()), "turn_id": str(discarded.id)},
    )
    assert invalid.status_code == 404


async def test_manager_can_publish_finished_sdr_calls_but_not_running_or_candidate_calls(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    manager, _, _ = await member(identity, practice, "SalesManager")
    sdr, participant, _ = await member(identity, practice)
    call = await start(identity, practice, sdr)
    base = f"/v1/organizations/{practice.tenant}/learning"
    body = {
        "id": str(uuid4()),
        "simulation_id": str(call),
        "participant_membership_id": str(participant),
        "title": "Replay de equipo",
    }
    result = await identity.api.post(
        base + "/replays", headers=identity.headers(manager), json=body
    )
    assert result.status_code in {404, 409}
    ended = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/simulations/{call}/end",
        headers=identity.headers(sdr),
        json={"expected_revision": 1},
    )
    assert ended.status_code == 200
    result = await identity.api.post(
        base + "/replays", headers=identity.headers(manager), json=body
    )
    assert result.status_code == 201, result.text
    candidate, candidate_id, _ = await member(identity, practice, "Candidate")
    result = await identity.api.post(
        base + "/replays",
        headers=identity.headers(manager),
        json={**body, "id": str(uuid4()), "participant_membership_id": str(candidate_id)},
    )
    assert result.status_code == 404
    assert (
        await identity.api.get(base + "/config", headers=identity.headers(candidate))
    ).status_code == 403


async def test_database_guards_quote_integrity_private_grants_and_tenant_context(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    await practice.turn("prefix")
    await close(practice, identity)
    published = await share(practice, identity)
    _, _, coach_user = await member(identity, practice, "Coach")
    scope = (
        "BEGIN; SET LOCAL ROLE pein_runtime; "
        f"SELECT set_config('app.user_id','{coach_user}',true); "
        f"SELECT set_config('app.organization_id','{practice.tenant}',true); "
    )
    statement = (
        scope
        + f"""
      INSERT INTO pein.learning_moments (
        id,organization_id,replay_id,simulation_id,turn_branch_id,turn_id,
        quote,title,explanation,industry,persona,product,status,revision,created_by,created_at)
      SELECT '{uuid4()}',organization_id,id,simulation_id,
        (payload->'turns'->0->>'branch_id')::uuid,(payload->'turns'->0->>'id')::uuid,
        'forged quote','A moment','An explanation',industry,persona,product,
        'PROPOSED',1,'{coach_user}',now()
      FROM pein.learning_replays WHERE id='{published["id"]}'; ROLLBACK;
    """
    )
    with pytest.raises(subprocess.CalledProcessError) as error:
        local_sql(statement)
    assert "moment must reference" in error.value.stderr
    foreign = local_sql(
        scope + f"SELECT set_config('app.organization_id','{uuid4()}',true); "
        "SELECT count(*) FROM pein.learning_replays; ROLLBACK;"
    )
    assert foreign.splitlines()[-2] == "0"
    assert (
        local_sql(
            "SELECT has_table_privilege('anon','pein.learning_replays','SELECT'), "
            "has_table_privilege('authenticated','pein.learning_moments','SELECT'), "
            "has_column_privilege('pein_runtime','pein.learning_replays','payload','UPDATE'), "
            "has_column_privilege('pein_runtime','pein.learning_replays','revoked_at','UPDATE')"
        )
        == "f|f|f|t"
    )
    assert local_sql("SELECT count(*) FROM pein.permissions WHERE code LIKE 'learning.%'") == "3"
