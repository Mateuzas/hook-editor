import pytest

from hook_editor.schema import TimelineError, validate_timeline


def test_sample_is_valid(sample_timeline):
    validate_timeline(sample_timeline)


def test_missing_required_field(sample_timeline):
    del sample_timeline["captions"]
    with pytest.raises(TimelineError, match="captions"):
        validate_timeline(sample_timeline)


def test_unknown_field_rejected(sample_timeline):
    sample_timeline["shots"][0]["opacity"] = 0.5
    with pytest.raises(TimelineError, match="opacity"):
        validate_timeline(sample_timeline)


def test_zoom_out_of_range(sample_timeline):
    sample_timeline["shots"][1]["zoom"] = 0.9
    with pytest.raises(TimelineError, match="shots/1/zoom"):
        validate_timeline(sample_timeline)


def test_gap_between_shots(sample_timeline):
    sample_timeline["shots"][0]["durationFrames"] -= 1
    with pytest.raises(TimelineError, match="gap"):
        validate_timeline(sample_timeline)


def test_overlap_between_shots(sample_timeline):
    sample_timeline["shots"][0]["durationFrames"] += 1
    with pytest.raises(TimelineError, match="overlap"):
        validate_timeline(sample_timeline)


def test_unknown_media(sample_timeline):
    sample_timeline["shots"][2]["mediaId"] = "nope"
    with pytest.raises(TimelineError, match="unknown mediaId"):
        validate_timeline(sample_timeline)


def test_shot_past_media_end(sample_timeline):
    sample_timeline["shots"][4]["sourceStartFrame"] = 100  # product clip is 150 frames, shot is 60
    with pytest.raises(TimelineError, match="past the end of media"):
        validate_timeline(sample_timeline)


def test_overlapping_captions(sample_timeline):
    sample_timeline["captions"][1]["startFrame"] = 5
    with pytest.raises(TimelineError, match="overlaps"):
        validate_timeline(sample_timeline)


def test_end_card_must_finish_at_end(sample_timeline):
    sample_timeline["durationFrames"] += 10
    with pytest.raises(TimelineError, match="endCard"):
        validate_timeline(sample_timeline)


def test_no_end_card_shots_cover_everything(sample_timeline):
    sample_timeline["endCard"] = None
    with pytest.raises(TimelineError, match="expected 360"):
        validate_timeline(sample_timeline)
    sample_timeline["durationFrames"] = 300
    sample_timeline["audio"]["sfx"] = [fx for fx in sample_timeline["audio"]["sfx"] if fx["atFrame"] < 300]
    validate_timeline(sample_timeline)


def test_too_many_interstitials(sample_timeline):
    it = sample_timeline["interstitials"][0]
    sample_timeline["interstitials"] = [it, it, it]
    with pytest.raises(TimelineError, match="interstitials"):
        validate_timeline(sample_timeline)
