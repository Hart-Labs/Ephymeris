"""The threshold check: each channel's threshold and noise read before a
recording, against a fake RHX streaming noise of a known size with spikes in it."""

from __future__ import annotations

import pytest

from ephymeris_sidecar.intan import service
from ephymeris_sidecar.intan.service import IntanNotReady
from ephymeris_sidecar.intan.tests.test_intan_service import config, rig  # noqa: F401 - a fixture

NOISE = {f"A-{n:03d}": 5.0 + n for n in range(32) if n != 7}  # A-007 is flat


@pytest.fixture(autouse=True)
def short_listen(monkeypatch):
    monkeypatch.setattr(service, "LISTEN_SETTLE_S", 0.05)
    monkeypatch.setattr(service, "LISTEN_GRACE_S", 1.0)


async def configured(rig, tmp_path, *, listen_s: float = 0.3, **fake):  # noqa: F811
    h = await rig(listen_s=listen_s, **{"noise_uv": NOISE, **fake})
    await h.service.configure("s1", config(tmp_path), "base")
    return h


async def test_noise_is_measured_through_the_spikes(rig, tmp_path):  # noqa: F811
    h = await configured(rig, tmp_path)
    h.fake.params["a-020.spikethresholdmicrovolts"] = "45"

    channels = {c["channel"]: c for c in await h.service.check_thresholds()}

    assert list(channels) == [f"A-{n:03d}" for n in range(32)]
    for name, noise in NOISE.items():
        assert channels[name]["noiseUv"] == pytest.approx(noise, rel=0.08), name
    assert channels["A-007"]["noiseUv"] is None
    assert channels["A-020"]["thresholdUv"] == 45 and channels["A-000"]["thresholdUv"] == -70
    assert channels["A-015"]["box"] == 1 and channels["A-016"]["box"] == 3


async def test_the_check_leaves_rhx_ready_to_record(rig, tmp_path):  # noqa: F811
    h = await configured(rig, tmp_path)
    await h.service.check_thresholds()

    p = h.fake.params
    assert p["runmode"] == "Stop"
    assert not [k for k, v in p.items() if k.endswith("enabledhigh") and v == "true"]
    assert {v for k, v in p.items() if k.endswith("spikethresholdmicrovolts")} == {"-70"}
    assert "set runmode record" not in h.fake.log
    status = h.service.status_json()
    assert status["state"] == "configured" and status["liveStreams"]
    await h.service.start_recording()
    assert h.service.is_recording


async def test_setting_up_again_after_a_check_keeps_the_open_sockets(rig, tmp_path):  # noqa: F811
    h = await configured(rig, tmp_path)
    await h.service.check_thresholds()
    before = h.fake._waveform, h.fake._spike
    await h.service.configure("s1", config(tmp_path), "base")
    assert (h.fake._waveform, h.fake._spike) == before
    assert len(await h.service.check_thresholds()) == 32


async def test_no_signal_is_said_and_rhx_is_stopped(rig, tmp_path):  # noqa: F811
    h = await configured(rig, tmp_path, noise_uv={})
    with pytest.raises(IntanNotReady, match="too little signal"):
        await h.service.check_thresholds()
    assert h.fake.params["runmode"] == "Stop"
    assert h.service.status_json()["state"] == "configured"


async def test_only_before_a_configured_recording_starts(rig, tmp_path):  # noqa: F811
    h = await rig(noise_uv=NOISE)
    with pytest.raises(IntanNotReady):
        await h.service.check_thresholds()
    await h.service.configure("s1", config(tmp_path), "base")
    await h.service.start_recording()
    with pytest.raises(IntanNotReady):
        await h.service.check_thresholds()
    with pytest.raises(IntanNotReady):
        await h.service.set_thresholds({"A-000": -90})
    assert h.fake.params["runmode"] == "Record"


async def test_single_channels_are_raised_and_the_rest_kept(rig, tmp_path):  # noqa: F811
    h = await configured(rig, tmp_path)
    await h.service.set_thresholds({"A-003": -90, "A-020": 110})
    p = h.fake.params
    assert p["a-003.spikethresholdmicrovolts"] == "-90" and p["a-020.spikethresholdmicrovolts"] == "110"
    assert p["a-004.spikethresholdmicrovolts"] == "-70"
    # Stored with each run's spike counts: no longer the one absolute value.
    assert h.service.recording.threshold["mode"] == "keep"


@pytest.mark.parametrize("bad", [{"B-000": -90}, {"A-000": 0}, {"A-000": -5001}])
async def test_a_threshold_rhx_should_not_get_is_refused(rig, tmp_path, bad):  # noqa: F811
    h = await configured(rig, tmp_path)
    with pytest.raises(IntanNotReady):
        await h.service.set_thresholds(bad)
    assert h.fake.params["a-000.spikethresholdmicrovolts"] == "-70"


async def test_an_rms_multiple_waits_for_rhx_to_measure(rig, tmp_path):  # noqa: F811
    """RHX 3.5.2 runs the board for seconds before it answers, past the
    ordinary reply timeout."""
    h = await rig(rms_measure_s=0.5)
    h.service._client._reply_timeout_s = 0.2
    rms = {"mode": "rms", "microvolts": -70, "rmsMultiple": 5.0, "negative": True}
    await h.service.configure("s1", config(tmp_path, threshold=rms), "base")
    assert h.service.status_json()["state"] == "configured"
