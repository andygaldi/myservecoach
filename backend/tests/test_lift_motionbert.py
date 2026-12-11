"""Tests for tools/lift_motionbert.py's input and axis handling. The lift itself needs torch, a
MotionBERT checkout and its weights, none of which the backend installs; these tests cover what
feeds the model and what reads its output."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.models import Frame, Keypoint
from tests.test_us_open_serves import TROPHY, as_file, synthetic_serve
from tools import lift_motionbert as lm
from tools import us_open_serves as uo
from tools.us_open_serves import J


def _frame(aspect: float = 16 / 9) -> Frame:
    points = {
        "nose": (0.50, 0.80), "left_shoulder": (0.45, 0.70), "right_shoulder": (0.55, 0.70),
        "left_elbow": (0.42, 0.60), "right_elbow": (0.58, 0.60), "left_wrist": (0.41, 0.50),
        "right_wrist": (0.59, 0.50), "left_hip": (0.47, 0.45), "right_hip": (0.53, 0.45),
        "left_knee": (0.47, 0.30), "right_knee": (0.53, 0.30), "left_ankle": (0.47, 0.15),
        "right_ankle": (0.53, 0.15),
    }
    keypoints = {n: Keypoint(x=x, y=y, confidence=0.9) for n, (x, y) in points.items()}
    keypoints["left_hip"] = Keypoint(x=0.47, y=0.45, confidence=0.5)
    return Frame(timestamp=0.0, keypoints=keypoints, aspect_ratio=aspect)


def test_frames_to_image_places_human36m_joints_in_width_units_y_down():
    image = lm.frames_to_image([_frame()])[0]
    aspect = 16 / 9
    assert image[J["left_ankle"], :2] == pytest.approx((0.47, (1 - 0.15) / aspect))
    assert image[J["pelvis"], :2] == pytest.approx((0.50, (1 - 0.45) / aspect))
    assert image[J["pelvis"], 2] == 0.5  # the less confident hip
    assert image[J["neck"], :2] == pytest.approx((0.50, (1 - 0.70) / aspect))
    assert image[J["spine"], 1] == pytest.approx((image[J["pelvis"], 1] + image[J["neck"], 1]) / 2)
    # The head sits above the nose (smaller y, y runs down), on the neck-to-nose line.
    assert image[J["head"], 0] == pytest.approx(0.50)
    assert image[J["head"], 1] < image[J["nose"], 1]


def test_clip_normalize_maps_the_clips_box_to_minus_one_to_one():
    image = lm.frames_to_image([_frame(), _frame()])
    out = lm.clip_normalize(image)
    assert out[..., :2].min() == pytest.approx(-1.0) or out[..., :2].max() == pytest.approx(1.0)
    assert out[..., :2].min() >= -1 and out[..., :2].max() <= 1
    # The taller side (head to ankles) spans the whole range; the box is centred on the clip.
    assert out[..., 1].max() - out[..., 1].min() == pytest.approx(2.0)
    assert (out[..., 0].max() + out[..., 0].min()) / 2 == pytest.approx(0.0, abs=1e-9)
    np.testing.assert_array_equal(out[..., 2], image[..., 2])


def test_resample_keeps_the_ends_and_interpolates():
    x = np.arange(4, dtype=float).reshape(4, 1, 1)  # 0..3 at 30 fps
    out = lm.resample(x, 30.0, 60.0)
    assert len(out) == 7
    np.testing.assert_allclose(out[:, 0, 0], [0, 0.5, 1, 1.5, 2, 2.5, 3])


def test_checkpoint_names_map_to_the_original_dstformer():
    names = [
        "backbone.spat_embed", "backbone.temp_embed", "backbone.joints_embed.weight", "backbone.norm.bias",
        "backbone.attn_regress.3.weight", "backbone.blocks_st.0.attn_s.qkv.weight",
        "backbone.blocks_ts.4.mlp_t.0.bias", "backbone.blocks_st.1.mlp_s.2.weight",
        "head.pre_logits.fc.weight", "head.fc.bias",
    ]
    mapped = lm.checkpoint_to_dstformer({n: i for i, n in enumerate(names)})
    assert mapped == {
        "pos_embed": 0, "temp_embed": 1, "joints_embed.weight": 2, "norm.bias": 3,
        "ts_attn.3.weight": 4, "blocks_st.0.attn_s.qkv.weight": 5,
        "blocks_ts.4.mlp_t.fc1.bias": 6, "blocks_st.1.mlp_s.fc2.weight": 7,
        "pre_logits.fc.weight": 8, "head.bias": 9,
    }


def test_flip_mirrors_and_undoes_itself():
    x = np.random.default_rng(0).normal(size=(5, 17, 3))
    f = lm.flip(x)
    assert f[0, J["left_wrist"], 0] == -x[0, J["right_wrist"], 0]
    assert f[0, J["left_wrist"], 1] == x[0, J["right_wrist"], 1]
    np.testing.assert_array_equal(lm.flip(f), x)


def test_camera_axes_turn_into_court_axes_without_mirroring():
    camera = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])  # right, down, away
    court = lm.camera_to_court(camera)
    np.testing.assert_allclose(court, [[1, 0, 0], [0, 0, -1], [0, 1, 0]])  # right, down, net
    assert np.linalg.det(court) == pytest.approx(1.0)
    # The files' axes are the same body mirrored: reading them back gives the court axes.
    k = np.random.default_rng(1).normal(size=(3, 17, 3))
    np.testing.assert_allclose(uo.court_frame(lm.camera_to_raw(k)), lm.camera_to_court(k))


def test_dataset_image_is_the_skeleton_seen_from_the_broadcast_camera():
    k = synthetic_serve()
    image = lm.dataset_image(as_file(k))
    # x right is the server's right; y runs down, so the head has the smallest y.
    assert image[0, J["right_shoulder"], 0] > image[0, J["left_shoulder"], 0]
    assert image[0, J["head"], 1] == image[0, :, 1].min()
    assert (image[..., 2] == 1).all()


def test_features_at_reads_each_event_feature():
    k = synthetic_serve()
    phases = uo.serve_events(k)
    features = lm.features_at(k, phases)
    assert features["front knee angle at trophy_pose"] == pytest.approx(uo.knee_angle(k[TROPHY]))
    assert len(features) == len(lm.EVENT_FEATURES)
    assert lm.features_at(k, {**phases, "trophy_pose": None}).keys() == {
        f"{n} at contact" for e, n in lm.EVENT_FEATURES if e == "contact"}
