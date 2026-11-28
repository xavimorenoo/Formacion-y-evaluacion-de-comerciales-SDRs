from app.shared.health.application_probe import ApplicationProbe
from app.shared.health.readiness import CheckReadiness


async def test_empty_readiness_configuration_does_not_claim_success() -> None:
    assert not (await CheckReadiness(()).execute()).is_ready


async def test_all_required_probes_must_be_ready() -> None:
    first = ApplicationProbe()
    second = ApplicationProbe()
    first.start()
    readiness = CheckReadiness((first, second))
    assert not (await readiness.execute()).is_ready
    second.start()
    assert (await readiness.execute()).is_ready
    first.stop()
    assert not (await readiness.execute()).is_ready
