from uuid import uuid4

from app.voice.domain.timings import TurnAudioTiming, voice_statistics


def test_complete_voice_ratio_uses_duration_instead_of_word_counts() -> None:
    first, second = uuid4(), uuid4()
    result = voice_statistics(
        (first, second),
        (
            TurnAudioTiming(first, "SDR", 8000, False),
            TurnAudioTiming(second, "PROSPECT", 2000, False),
        ),
    )
    assert result.status == "COMPLETE"
    assert (result.sdr_percent, result.prospect_percent) == (80, 20)
    assert result.basis == "RECORDED_AUDIO_DURATION"


def test_partial_or_mixed_call_does_not_present_a_duration_ratio() -> None:
    first, second = uuid4(), uuid4()
    result = voice_statistics((first, second), (TurnAudioTiming(first, "SDR", 8000, False),))
    assert result.status == "PARTIAL" and result.covered_turns == 1
    assert result.sdr_percent is result.prospect_percent is None


def test_discarded_or_unrelated_audio_does_not_change_the_current_ratio() -> None:
    first, second, discarded = uuid4(), uuid4(), uuid4()
    result = voice_statistics(
        (first, second),
        (
            TurnAudioTiming(first, "SDR", 1000, False),
            TurnAudioTiming(second, "PROSPECT", 1000, False),
            TurnAudioTiming(discarded, "SDR", 30000, True),
        ),
    )
    assert result.sdr_percent == 50 and result.is_fake is False


def test_no_audio_and_empty_transcript_are_unavailable_not_zero_percent() -> None:
    for expected in ((), (uuid4(),)):
        result = voice_statistics(expected, ())
        assert result.status == "NONE"
        assert result.sdr_percent is result.prospect_percent is None


def test_fake_audio_is_identified_and_repeated_metadata_is_counted_once() -> None:
    first, second = uuid4(), uuid4()
    input_audio = TurnAudioTiming(first, "SDR", 1000, True)
    result = voice_statistics(
        (first, second),
        (
            input_audio,
            input_audio,
            TurnAudioTiming(second, "PROSPECT", 250, True),
        ),
    )
    assert result.is_fake is True and result.covered_turns == 2
    assert result.sdr_percent == 80
