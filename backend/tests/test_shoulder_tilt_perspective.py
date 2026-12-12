"""P7i part 6a2: the shoulder tilt perspective check's pinhole projection.

Intent: the approved plan's rule that shoulder tilt stays graded only if a phone 3 to 8 m behind
and 0.8 to 1.5 m high moves it less than the pros' spread. The check is only as good as its camera:
a phone above a shoulder line sees the nearer shoulder lower, one below it sees it higher, and the
phone's height is above the ground, not above the pelvis.
"""

import numpy as np
import pytest

from app.engine import movement as mv
from tools import shoulder_tilt_perspective as stp
from tools import us_open_serves as uo

TILT = next(f for f in mv.FEATURES if f.name == "shoulder tilt").read


def _pose(shoulder_height_m: float, front_nearer: bool) -> np.ndarray:
    """A standing server, ankles on the ground and the pelvis 1.0 m up, whose shoulder line is
    turned side-on: the front (left) shoulder 0.3 m nearer the camera than the back one, or the
    reverse. Dataset units, x the server's right, y toward the net, z up."""
    pose = np.zeros((17, 3))
    m = 1 / stp.METRES_PER_UNIT
    pose[:, 2] = 1.0 * m
    for name in ("left_ankle", "right_ankle"):
        pose[uo.J[name], 2] = 0.0
    for name, depth in (("left_shoulder", -0.3 if front_nearer else 0.3), ("right_shoulder", 0.3 if front_nearer else -0.3)):
        pose[uo.J[name]] = [0.0, depth * m / stp.DEPTH_STRETCH, shoulder_height_m * m]
    return pose


@pytest.mark.parametrize("phone_m, nearer, sign", [
    (1.5, True, -1),   # phone above the shoulders: the nearer one reads lower, so front minus back is negative
    (1.5, False, +1),
    (0.8, True, +1),   # phone below them: the nearer one reads higher
    (0.8, False, -1),
])
def test_the_nearer_shoulder_reads_lower_from_a_phone_above_it_and_higher_from_below(phone_m, nearer, sign):
    assert np.sign(TILT(stp.project(_pose(1.4, nearer), 3.0, phone_m))) == sign


@pytest.mark.parametrize("nearer", [True, False])
def test_a_phone_level_with_the_shoulders_sees_them_level_whichever_is_nearer(nearer):
    # Height is measured from the ground: a phone at the shoulders' 1.4 m, not 1.4 m above the pelvis.
    assert TILT(stp.project(_pose(1.4, nearer), 3.0, 1.4)) == pytest.approx(0.0, abs=1e-6)
