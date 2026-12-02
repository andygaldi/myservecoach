import pytest

from app.models import Frame
from app.services import goal_session_buffer


@pytest.fixture(autouse=True)
def _reset_buffer():
    goal_session_buffer.clear_all()
    yield
    goal_session_buffer.clear_all()


def _triple(local_ts: float) -> tuple[float, Frame, list]:
    return (local_ts, Frame(timestamp=local_ts, keypoints={}), [])


def test_append_chunk_starts_at_zero_offset():
    sampled = [_triple(0.0), _triple(1 / 30.0)]
    buffer = goal_session_buffer.append_chunk("s1", chunk_duration=2.0, sampled=sampled)

    assert [f.timestamp for f in buffer.frames] == pytest.approx([0.0, 1 / 30.0])


def test_append_chunk_keeps_each_frames_aspect_ratio():
    frame = Frame(timestamp=0.5, keypoints={}, aspect_ratio=0.5625)
    buffer = goal_session_buffer.append_chunk("s-aspect", 2.0, [(0.5, frame, [])])
    assert buffer.frames[0].aspect_ratio == 0.5625


def test_second_chunk_offsets_past_first_chunks_timestamps():
    # chunk_duration is the real video duration, deliberately decoupled here from
    # sampled-frame-count/stride math — proves the offset comes from the passed-in real
    # duration, not an approximation derived from the sampled triples (the drift bug this
    # guards against).
    first = [_triple(0.0), _triple(1 / 30.0)]
    goal_session_buffer.append_chunk("s1", chunk_duration=2.07, sampled=first)

    second = [_triple(0.0), _triple(1 / 30.0)]
    buffer = goal_session_buffer.append_chunk("s1", chunk_duration=2.0, sampled=second)

    assert buffer.frames[2].timestamp == pytest.approx(2.07)
    assert buffer.frames[3].timestamp == pytest.approx(2.07 + 1 / 30.0)
    assert buffer.frames[2].timestamp > buffer.frames[1].timestamp


def test_append_chunk_accumulates_detections_parallel_to_frames():
    sampled = [_triple(0.0)]
    buffer = goal_session_buffer.append_chunk("s1", chunk_duration=2.0, sampled=sampled)

    assert len(buffer.detections) == len(buffer.frames) == 1


def test_evict_removes_present_session():
    goal_session_buffer.append_chunk("s1", chunk_duration=2.0, sampled=[_triple(0.0)])
    goal_session_buffer.evict("s1")

    # A fresh append after eviction starts a new buffer at offset 0.
    buffer = goal_session_buffer.append_chunk("s1", chunk_duration=2.0, sampled=[_triple(0.0)])
    assert len(buffer.frames) == 1
    assert buffer.frames[0].timestamp == pytest.approx(0.0)


def test_evict_missing_session_is_a_noop():
    goal_session_buffer.evict("does-not-exist")  # must not raise


def test_clear_all_empties_module_dict():
    goal_session_buffer.append_chunk("s1", chunk_duration=2.0, sampled=[_triple(0.0)])
    goal_session_buffer.clear_all()

    buffer = goal_session_buffer.append_chunk("s1", chunk_duration=2.0, sampled=[_triple(0.0)])
    assert len(buffer.frames) == 1
