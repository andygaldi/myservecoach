import os
from functools import lru_cache

import numpy as np
from ultralytics import YOLO

from app.models import BoundingBox, Detection

DETECTION_CLASS_MAP: dict[int, str] = {
    32: "ball",  # COCO "sports ball"
    38: "racket",  # COCO "tennis racket"
}

PERSON_CLASS_ID = 0  # COCO "person"

# A tossed ball is a few pixels wide in a 720x1280 phone frame. At ultralytics' default input size
# (640) it shrinks below what yolo11n sees; at 1280 (the frame's long side, the size the app
# samples) it is found in 87% instead of 57% of behind-server toss frames, for ~30 ms more per
# frame (measured on the hand-labeled toss windows; see the P7d entry in specs/roadmap.md). Inputs larger than this are
# letterboxed down to it.
DETECTION_IMAGE_SIZE = 1280


def default_detection_device() -> str:
    """DETECTION_MODEL_DEVICE if set, else the host's GPU: NVIDIA (cuda), then Apple (mps), else the
    processor. At input size 1280 the detector is most of Set Goal's per-frame cost (about 50 ms
    against 10 ms for pose), and on the processor alone Set Goal at stride 2 runs at 1.1x realtime
    against a 1.5x gate; with the detector on Apple's GPU and pose on the
    processor it runs at 2.3x to 2.6x. The cuda branch is unmeasured: no NVIDIA
    host was available.
    """
    configured = os.environ.get("DETECTION_MODEL_DEVICE")
    if configured:
        return configured
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def map_yolo_results_to_detections(
    boxes, width: int, height: int, confidence_threshold: float
) -> list[Detection]:
    """Map a single frame's YOLO `Boxes` result to the backend detection schema.

    Filters to only the racket/ball classes and the given confidence threshold,
    normalizes pixel coordinates to 0-1, and y-flips them to match the Vision-derived
    convention (origin bottom-left, y increasing upward) that `map_coco17_to_backend_schema`
    established for pose keypoints, so detection and pose signals share one coordinate
    system when P4 combines them. The y-flip inverts which raw coordinate is smaller, so
    the flipped min/max are re-sorted to preserve the y_min < y_max invariant.
    """
    detections: list[Detection] = []
    for cls, conf, xyxy in zip(boxes.cls, boxes.conf, boxes.xyxy):
        class_id = int(cls)
        if class_id not in DETECTION_CLASS_MAP:
            continue
        confidence = float(conf)
        if confidence < confidence_threshold:
            continue

        x_min, y_min, x_max, y_max = (float(v) for v in xyxy)
        flipped_y_min = 1.0 - (y_max / height)
        flipped_y_max = 1.0 - (y_min / height)

        detections.append(
            Detection(
                label=DETECTION_CLASS_MAP[class_id],
                confidence=confidence,
                bbox=BoundingBox(
                    x_min=x_min / width,
                    y_min=flipped_y_min,
                    x_max=x_max / width,
                    y_max=flipped_y_max,
                ),
            )
        )
    return detections


def select_largest_person_box(boxes) -> list[float] | None:
    """The largest-area COCO "person" box in a frame's YOLO `Boxes` result, pixel xyxy,
    unflipped and unnormalized — or None if no person box is present.

    Largest-area, not highest-confidence — mirrors `select_primary_person`'s "the server fills
    the frame, bystanders don't" rule (pose_model.py). Picking by confidence instead lets a
    crisp background figure win and silently swaps the tracked subject mid-clip.
    """
    people = [
        [float(v) for v in xyxy]
        for cls, xyxy in zip(boxes.cls, boxes.xyxy)
        if int(cls) == PERSON_CLASS_ID
    ]
    return max(people, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), default=None)


class ObjectDetectionModel:
    """Wraps ultralytics.YOLO for racket/ball detection, lazily loading the model."""

    def __init__(
        self,
        device: str | None = None,
        weights: str = "yolo11n.pt",
        confidence_threshold: float = 0.25,
        image_size: int = DETECTION_IMAGE_SIZE,
    ):
        self.device = device or default_detection_device()
        self.weights = weights
        self.confidence_threshold = confidence_threshold
        self.image_size = image_size
        self._model: YOLO | None = None

    def infer(self, image: np.ndarray) -> list[Detection]:
        if self._model is None:
            self._model = YOLO(self.weights)
        results = self._model.predict(
            image, device=self.device, conf=self.confidence_threshold, imgsz=self.image_size, verbose=False
        )
        h, w = image.shape[:2]
        return map_yolo_results_to_detections(results[0].boxes, w, h, self.confidence_threshold)

    def infer_with_person(self, image: np.ndarray) -> tuple[list[Detection], list[float] | None]:
        """One YOLO pass yielding both racket/ball detections and the largest-area person box.

        The person box is pixel xyxy, unflipped and unnormalized — unlike `infer`'s
        `Detection.bbox`, this feeds directly into `RTMPoseModel.infer`'s `person_bbox`, which
        expects the same pixel convention rtmlib's own YOLOX detector would have produced, not
        the backend's normalized/y-flipped coordinate schema.
        """
        if self._model is None:
            self._model = YOLO(self.weights)
        boxes = self._model.predict(
            image, device=self.device, conf=self.confidence_threshold, imgsz=self.image_size, verbose=False
        )[0].boxes
        h, w = image.shape[:2]
        detections = map_yolo_results_to_detections(boxes, w, h, self.confidence_threshold)
        return detections, select_largest_person_box(boxes)


@lru_cache(maxsize=1)
def get_object_detection_model() -> ObjectDetectionModel:
    return ObjectDetectionModel()
