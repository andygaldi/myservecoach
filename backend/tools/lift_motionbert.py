#!/usr/bin/env python3
"""
lift_motionbert.py — lifts 2D serve keypoints to 3D with MotionBERT, to see whether our own
court-level pro clips read in 3D like the 2024 US Open 3D serve dataset does.

The dataset's skeletons came from a MotionBERT model its authors fine-tuned on broadcast tennis;
those weights are not published. This tool uses the public MotionBERT model fine-tuned on
Human3.6M, as OpenMMLab's MMPose publishes it (motionbert_ft_h36m-d80af323_20230531.pth), and two
checks:

1. Re-lifting the dataset's own 2D (its skeletons seen from the broadcast camera) with the public
   model, against the dataset's 3D: does the public model give the same depth?
2. Lifting our labeled court-level fixtures, against the dataset's serves of the same pro: does a
   lifted court clip read the same features at the same phases?

Both read `us_open_serves.depth_recovery` (how much of the depth a rigid skeleton needs the lifter
gave) and the 3D features of `serve_movement`.

Needs, none of which the backend installs or this repository holds:
- torch (the backend's requirements do not include it);
- a MotionBERT checkout for its model code (Apache-2.0, https://github.com/Walter0807/MotionBERT),
  given as --motionbert-repo; its `lib/model/DSTformer.py` is imported from there;
- the checkpoint above (Apache-2.0), given as --weights; it loads with torch's weights-only loader.

Usage:
    python backend/tools/lift_motionbert.py --motionbert-repo ~/src/MotionBERT \\
        --weights motionbert_ft_h36m-d80af323_20230531.pth \\
        --data backend/tools/calibration_data/us_open_2024
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.models import Frame
from tools import serve_movement as sm
from tools import us_open_serves as uo
from tools.us_open_serves import H36M_JOINTS, J

# MotionBERT reads at most this many frames at once (its temporal embedding's length).
MAX_FRAMES = 243
# Rate the clips are lifted at: the dataset's own (broadcast video). Our 30 fps fixtures are
# interpolated up to it so both lifts see the same motion per frame.
LIFT_FPS = 60.0
# Human3.6M's head joint is the eyes' midpoint; our fixtures keep no eyes, so it is placed this far
# from the nose, along the neck-to-nose line, as a share of that line (eyes sit about 4 cm above
# a nose 25 cm above the shoulder line).
HEAD_ABOVE_NOSE = 0.15

_FLIP = [J[uo._other_side(name)] for name in H36M_JOINTS]


# ---------------------------------------------------------------------------
# 2D input
# ---------------------------------------------------------------------------

def frames_to_image(frames: list[Frame]) -> np.ndarray:
    """(frames, 17, 3): each Human3.6M joint's image position, x right and y down, both in units of
    the image width, with its confidence. Pelvis, spine and thorax are midpoints, as MotionBERT's
    own COCO-to-Human3.6M mapping makes them; the head is placed by HEAD_ABOVE_NOSE."""
    out = np.zeros((len(frames), 17, 3))
    for t, f in enumerate(frames):
        aspect = f.aspect_ratio or 1.0
        for name in ("nose",) + tuple(n for n in H36M_JOINTS if n.startswith(("left_", "right_"))):
            kp = f.keypoints.get(name)
            if kp is not None:
                out[t, J[name]] = (kp.x, (1.0 - kp.y) / aspect, kp.confidence)
        hips = (out[t, J["left_hip"]] + out[t, J["right_hip"]]) / 2
        thorax = (out[t, J["left_shoulder"]] + out[t, J["right_shoulder"]]) / 2
        hips[2] = min(out[t, J["left_hip"], 2], out[t, J["right_hip"], 2])
        thorax[2] = min(out[t, J["left_shoulder"], 2], out[t, J["right_shoulder"], 2])
        out[t, J["pelvis"]], out[t, J["neck"]] = hips, thorax
        out[t, J["spine"]] = (hips + thorax) / 2
        nose = out[t, J["nose"]]
        out[t, J["head"], :2] = nose[:2] + HEAD_ABOVE_NOSE * (nose[:2] - thorax[:2])
        out[t, J["head"], 2] = min(nose[2], thorax[2])
    return out


def clip_normalize(image: np.ndarray) -> np.ndarray:
    """MotionBERT's own input scaling for video in the wild (its `crop_scale` at ratio 1): the
    square around every confident keypoint of the clip, by its longer side, maps to -1 to 1.

    The public model reads depth from where a body sits on the screen as well as from its shape.
    With the screen scaling it was trained on (positions over the image width), Carlos Alcaraz
    standing before a serve in four of our clips came out leaning 12 to 50 degrees toward the net,
    depending on where and how big he was in the frame; scaled to each clip's own box he leaned 6
    to 13 degrees toward the camera, about what a camera a little above court level shows. The
    dataset's skeletons stand about 1.3 tall, as this scaling makes them (a serve's box is as tall
    as the raised hitting arm reaches)."""
    out = image.copy()
    seen = image[..., 2] > 0
    xy = image[..., :2][seen]
    low, high = xy.min(axis=0), xy.max(axis=0)
    side = float(max(high - low))
    corner = (low + high - side) / 2
    out[..., :2] = np.clip(((image[..., :2] - corner) / side - 0.5) * 2, -1, 1)
    return out


def resample(x: np.ndarray, fps_in: float, fps_out: float) -> np.ndarray:
    """`x` (frames first) linearly interpolated from `fps_in` to `fps_out`, same start and end."""
    n_out = int(round((len(x) - 1) * fps_out / fps_in)) + 1
    t_in = np.arange(len(x)) / fps_in
    t_out = np.arange(n_out) / fps_out
    flat = x.reshape(len(x), -1)
    return np.stack([np.interp(t_out, t_in, flat[:, i]) for i in range(flat.shape[1])], axis=1).reshape((n_out,) + x.shape[1:])


def dataset_image(raw: np.ndarray) -> np.ndarray:
    """The 2D the dataset's lifter saw, as near as its files keep it: each 3D skeleton (raw file
    axes) as the broadcast camera sees it (x right, y down), confidence 1. The files hold the
    pelvis still, so the server's travel across the image is gone."""
    out = np.ones(raw.shape)
    out[..., 0], out[..., 1] = -raw[..., 0], -raw[..., 2]
    return out


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

def checkpoint_to_dstformer(state_dict: dict) -> dict:
    """MMPose's parameter names for MotionBERT as the original DSTformer names them."""
    out = {}
    for key, value in state_dict.items():
        key = key.removeprefix("backbone.")
        key = key.replace("spat_embed", "pos_embed").replace("attn_regress", "ts_attn")
        key = key.replace(".mlp_s.0.", ".mlp_s.fc1.").replace(".mlp_s.2.", ".mlp_s.fc2.")
        key = key.replace(".mlp_t.0.", ".mlp_t.fc1.").replace(".mlp_t.2.", ".mlp_t.fc2.")
        key = key.replace("head.pre_logits.fc.", "pre_logits.fc.").replace("head.fc.", "head.")
        out[key] = value
    return out


def load_model(repo: Path, weights: Path):
    """The DSTformer of MMPose's fine-tuned Human3.6M MotionBERT, in evaluation mode."""
    import builtins

    import torch

    sys.path.insert(0, str(repo))
    from lib.model.DSTformer import DSTformer

    # The checkpoint stores a few numpy values beside the tensors; allow exactly those.
    allowed = [(np._core.multiarray._reconstruct, "numpy.core.multiarray._reconstruct"),
               (np._core.multiarray.scalar, "numpy.core.multiarray.scalar"), np.ndarray, np.dtype, builtins.bytes]
    allowed += [type(np.dtype(t)) for t in ("float64", "float32", "int64", "int32", "bool", "uint8")]
    with torch.serialization.safe_globals(allowed):
        checkpoint = torch.load(weights, map_location="cpu", weights_only=True)
    model = DSTformer(dim_in=3, dim_out=3, dim_feat=512, dim_rep=512, depth=5, num_heads=8, mlp_ratio=2,
                      num_joints=17, maxlen=MAX_FRAMES, att_fuse=True)
    model.load_state_dict(checkpoint_to_dstformer(checkpoint["state_dict"]), strict=True)
    return model.eval()


def flip(x: np.ndarray) -> np.ndarray:
    """Left-right mirror of normalized keypoints or a lifted skeleton (x negated, sides swapped)."""
    out = x[:, _FLIP].copy()
    out[..., 0] = -out[..., 0]
    return out


def lift(model, keypoints: np.ndarray) -> np.ndarray:
    """(frames, 17, 3) normalized 2D with confidence to root-relative 3D in camera axes (x right,
    y down, z away from the camera), averaged with the lift of the mirrored input as MMPose's
    test setting does. Clips longer than MAX_FRAMES lift in overlapping windows."""
    import torch

    def run(x: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            return model(torch.from_numpy(x[None].astype(np.float32)))[0].numpy().astype(float)

    def both(x: np.ndarray) -> np.ndarray:
        return (run(x) + flip(run(flip(x)))) / 2

    n = len(keypoints)
    if n <= MAX_FRAMES:
        out = both(keypoints)
    else:
        out, weight = np.zeros((n, 17, 3)), np.zeros((n, 1, 1))
        for start in list(range(0, n - MAX_FRAMES, MAX_FRAMES // 2)) + [n - MAX_FRAMES]:
            out[start:start + MAX_FRAMES] += both(keypoints[start:start + MAX_FRAMES])
            weight[start:start + MAX_FRAMES] += 1
        out /= weight
    return out - out[:, :1]


def camera_to_court(k: np.ndarray) -> np.ndarray:
    """Camera axes behind the server (x right, y down, z toward the net) to `us_open_serves`'
    court axes (x right, y toward the net, z up): a rotation, so the body keeps its handedness."""
    return np.stack([k[..., 0], k[..., 2], -k[..., 1]], axis=-1)


def camera_to_raw(k: np.ndarray) -> np.ndarray:
    """Camera axes to the dataset files' own (mirrored) axes, for `depth_recovery`."""
    return np.stack([-k[..., 0], k[..., 2], -k[..., 1]], axis=-1)


# ---------------------------------------------------------------------------
# Comparisons
# ---------------------------------------------------------------------------

EVENT_FEATURES = [
    ("trophy_pose", "front knee angle"), ("trophy_pose", "back knee angle"),
    ("trophy_pose", "trunk lean to the net"), ("trophy_pose", "trunk lean to the left"),
    ("trophy_pose", "hitting upper arm from torso"), ("trophy_pose", "hitting elbow angle"),
    ("trophy_pose", "toss arm from vertical"), ("trophy_pose", "shoulder turn"), ("trophy_pose", "hip turn"),
    ("contact", "front knee angle"), ("contact", "trunk lean to the net"), ("contact", "trunk lean to the left"),
    ("contact", "hitting upper arm from torso"),
]


def features_at(k: np.ndarray, phases: dict[str, int | None]) -> dict[str, float]:
    """`EVENT_FEATURES` read on a levelled 3D skeleton (court axes) at its phase frames."""
    return {f"{name} at {event}": sm.FEATURES_3D[name](k[phases[event]])
            for event, name in EVENT_FEATURES if phases.get(event) is not None}


def relift_dataset(model, data: Path, readings: list[uo.ServeReading]) -> list[dict]:
    """Each serve's 2D, re-lifted by the public model: its depth share and the feature gaps to the
    dataset's own 3D at the same phases."""
    out = []
    for r in readings:
        raw = np.load(data / "keypoints" / r.id)
        lifted_raw = camera_to_raw(lift(model, clip_normalize(dataset_image(raw))))
        theirs = uo.load_court_serve(data / "keypoints" / r.id, r.pro, r.pitch)
        k = uo.court_frame(lifted_raw)
        if r.pro in uo.LEFT_HANDED:
            k = uo.mirror(k)
        mine = uo.level(k, r.pitch)
        out.append({"id": r.id, "pro": r.pro, "raw_theirs": raw, "raw_mine": lifted_raw,
                    "theirs": features_at(theirs, r.phases), "mine": features_at(mine, r.phases)})
    return out


def lift_fixtures(model, labels: dict, fixtures_dir: Path, view: str = "behind_server") -> list[dict]:
    """Our labeled pro fixtures of `view`, lifted: raw-axes skeleton and features at the labeled
    phases."""
    from tools.left_right_check import load_fixture  # local: pulls in the segmentation stack

    out = []
    for s in labels["serves"]:
        path = fixtures_dir / f"{s['id']}.json.gz"
        if s["view"] != view or not path.exists():
            continue
        frames = load_fixture(path)
        fps = 1 / float(np.median(np.diff([f.timestamp for f in frames])))
        lifted = lift(model, clip_normalize(resample(frames_to_image(frames), fps, LIFT_FPS)))
        k = camera_to_court(lifted)
        start = frames[0].timestamp
        phases = {p: int(round((t - start) * LIFT_FPS)) for p, t in s["phases"].items()}
        lean = uo.quiet_stance_lean(k, phases["contact"])
        k = uo.level(k, lean if lean is not None else 0.0)
        out.append({"id": s["id"], "pro": s["pro"], "raw": camera_to_raw(lifted), "lean": lean, "features": features_at(k, phases)})
    return out


def _depths(raws: list[np.ndarray]) -> str:
    return ", ".join(f"{name} {uo.depth_recovery(raws, bones):.2f}" for name, bones in uo.DEPTH_BONES.items())


def main() -> None:
    parser = argparse.ArgumentParser(description="Lift serve keypoints with MotionBERT and compare with the US Open 3D dataset.")
    parser.add_argument("--motionbert-repo", type=Path, required=True, help="A MotionBERT checkout (for lib/model/DSTformer.py).")
    parser.add_argument("--weights", type=Path, required=True, help="MMPose's motionbert_ft_h36m checkpoint.")
    parser.add_argument("--data", type=Path, required=True, help="US Open dataset folder (metadata and keypoints/).")
    parser.add_argument("--labels", type=Path, default=Path(__file__).parent / "pro_phase_labels.json")
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).parent.parent / "tests/fixtures/pro_serves")
    parser.add_argument("--relift", type=int, default=300, help="How many dataset serves to re-lift (every Alcaraz serve, then evenly spread).")
    args = parser.parse_args()

    model = load_model(args.motionbert_repo, args.weights)
    readings, _, _ = uo.read_dataset(args.data, 3.0, None)

    alcaraz = [r for r in readings if r.pro == "Carlos Alcaraz"]
    others = [r for r in readings if r.pro != "Carlos Alcaraz"]
    step = max(1, len(others) // max(1, args.relift - len(alcaraz)))
    sample = alcaraz + others[::step][: max(0, args.relift - len(alcaraz))]
    relifted = relift_dataset(model, args.data, sample)
    print(f"===== the dataset's own 2D re-lifted by the public model: {len(relifted)} serves =====")
    print("depth given, share of a rigid skeleton's: dataset's lifter " + _depths([r["raw_theirs"] for r in relifted]))
    print("                                          public model     " + _depths([r["raw_mine"] for r in relifted]))
    for key in relifted[0]["theirs"]:
        gaps = [r["mine"][key] - r["theirs"][key] for r in relifted if key in r["mine"] and key in r["theirs"]]
        spread = statistics.pstdev([r["theirs"][key] for r in relifted if key in r["theirs"]])
        print(f"  {key}: public minus dataset median {statistics.median(gaps):+.1f}, middle 80% "
              f"{np.quantile(gaps, 0.1):+.1f} to {np.quantile(gaps, 0.9):+.1f} degrees; dataset spread (SD) {spread:.1f}")

    labels = json.loads(args.labels.read_text())
    lifted = lift_fixtures(model, labels, args.fixtures)
    print(f"\n===== our court-level behind-the-server fixtures lifted by the public model: {len(lifted)} serves =====")
    print("depth given: " + _depths([f["raw"] for f in lifted]))
    print("quiet-stance lean (degrees): " + ", ".join(f"{f['lean']:.1f}" for f in lifted if f["lean"] is not None))
    for pro in sorted({f["pro"] for f in lifted}):
        mine = [f for f in lifted if f["pro"] == pro]
        theirs = [r for r in readings if r.pro == pro]
        if not theirs:
            print(f"  {pro}: {len(mine)} lifted fixtures; no US Open serves to compare")
            continue
        print(f"  {pro}: {len(mine)} lifted fixtures vs {len(theirs)} US Open serves (dataset 3D)")
        rows = {r.id: r for r in theirs}
        data_features = [features_at(uo.load_court_serve(args.data / "keypoints" / r.id, r.pro, r.pitch), r.phases) for r in rows.values()]
        for key in mine[0]["features"]:
            a = [f["features"][key] for f in mine if key in f["features"]]
            b = [d[key] for d in data_features if key in d]
            print(f"    {key}: lifted fixtures median {statistics.median(a):.1f}, US Open median {statistics.median(b):.1f} "
                  f"(middle 80% {np.quantile(b, 0.1):.1f} to {np.quantile(b, 0.9):.1f})")


if __name__ == "__main__":
    main()
