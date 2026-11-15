"""Pose geometry, robust calibration and hysteresis for PostureGuard."""
import logging
import math
import os
import time
from dataclasses import dataclass, fields
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import mediapipe as mp
import numpy as np
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
logger = logging.getLogger(__name__)


@dataclass
class PostureMetrics:
    head_drop: float
    shoulder_width: float
    shoulder_tilt_deg: float
    nose_z: float
    lean_in: float
    visibility: float


@dataclass
class BaselineProfile:
    head_drop: float
    shoulder_width: float
    shoulder_tilt_deg: float
    nose_z: float


class PostureAnalyzer:
    """Extract pose metrics; main.py owns debounce, state and MQTT alerts."""

    MIN_VISIBILITY = 0.65
    CALIBRATION_MIN_VISIBILITY = 0.80

    def __init__(
        self, coord_smooth_factor: float = 0.70,
        metric_ema_beta: float = 0.80, ema_beta: Optional[float] = None,
    ) -> None:
        self.coord_smooth = float(os.getenv(
            "COORD_SMOOTH_FACTOR", str(coord_smooth_factor)))
        self.ema_beta = float(os.getenv(
            "METRIC_EMA_BETA", str(metric_ema_beta if ema_beta is None else ema_beta)))
        if not (0 <= self.coord_smooth < 1 and 0 <= self.ema_beta < 1):
            raise ValueError("Smoothing factors must be in [0, 1)")
        self.MIN_VISIBILITY = float(os.getenv("MIN_VISIBILITY", "0.65"))
        self.CALIBRATION_MIN_VISIBILITY = float(os.getenv(
            "CALIBRATION_MIN_VISIBILITY", "0.80"))
        self.bad_threshold = float(os.getenv("POSTURE_BAD_THRESHOLD", "0.15"))
        self.good_threshold = float(os.getenv("POSTURE_GOOD_THRESHOLD", "0.08"))
        self.tilt_bad = float(os.getenv("TILT_BAD_DEG", "10.0"))
        self.tilt_good = float(os.getenv("TILT_GOOD_DEG", "5.0"))
        self.motion_limit = float(os.getenv("CALIBRATION_MOTION_PX", "20.0"))
        self.depth_weight = float(os.getenv("DEPTH_WIDTH_WEIGHT", "0.6"))
        if not (0 <= self.good_threshold < self.bad_threshold
                and 0 <= self.tilt_good < self.tilt_bad
                and 0 <= self.depth_weight <= 1 and self.motion_limit > 0
                and 0 <= self.MIN_VISIBILITY <= self.CALIBRATION_MIN_VISIBILITY <= 1):
            raise ValueError("Invalid posture or calibration thresholds")
        self.baseline: Optional[BaselineProfile] = None
        self.is_calibrating = False
        self.calibration_start_time: Optional[float] = None
        self.calibration_duration_s = 5.0
        self._calibration_samples: List[PostureMetrics] = []
        self._calibration_shoulder_xs: List[float] = []
        self._reset_filters()
        self._last_timestamp_ms = -1
        self._pose = None
        self._landmarker = None
        # API availability, rather than a version number, selects the backend.
        if hasattr(mp, "solutions") and hasattr(mp.solutions, "pose"):
            self._pose = mp.solutions.pose.Pose(
                model_complexity=1, enable_segmentation=False,
                min_detection_confidence=0.5, min_tracking_confidence=0.5)
        else:
            from mediapipe.tasks import python
            from mediapipe.tasks.python import vision
            model = Path(os.getenv("POSE_MODEL_PATH", str(
                Path(__file__).with_name("pose_landmarker_full.task"))))
            if not model.is_file():
                raise FileNotFoundError("Pose model missing: %s" % model)
            self._landmarker = vision.PoseLandmarker.create_from_options(
                vision.PoseLandmarkerOptions(
                    base_options=python.BaseOptions(model_asset_path=str(model)),
                    running_mode=vision.RunningMode.VIDEO, num_poses=1,
                    output_segmentation_masks=False))

    def _reset_filters(self) -> None:
        self._prev_nose: Optional[np.ndarray] = None
        self._prev_l: Optional[np.ndarray] = None
        self._prev_r: Optional[np.ndarray] = None
        self._smoothed_metrics: Optional[PostureMetrics] = None
        self._is_in_bad_state = False

    def start_calibration(self, duration_s: float = 5.0) -> None:
        if not math.isfinite(duration_s) or duration_s <= 0:
            raise ValueError("Calibration duration must be positive")
        self.is_calibrating = True
        # Kept as wall time because main.py uses time.time() for its countdown.
        self.calibration_start_time = time.time()
        self.calibration_duration_s = duration_s
        self.baseline = None
        self._calibration_samples.clear()
        self._calibration_shoulder_xs.clear()
        self._reset_filters()
        logger.info("Starting %.1fs upright calibration", duration_s)

    def process_frame(self, frame: np.ndarray) -> Tuple[
        Optional[PostureMetrics], Optional[List[str]], np.ndarray
    ]:
        annotated = frame.copy()
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if self._pose is not None:
            result = self._pose.process(rgb)
            landmarks = (result.pose_landmarks.landmark
                         if result.pose_landmarks else None)
        else:
            timestamp = max(self._last_timestamp_ms + 1,
                            time.monotonic_ns() // 1_000_000)
            self._last_timestamp_ms = timestamp
            result = self._landmarker.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB,
                         data=np.ascontiguousarray(rgb)), timestamp)
            landmarks = result.pose_landmarks[0] if result.pose_landmarks else None
        if not landmarks:
            self._reset_filters()
            return None, None, annotated
        key = [landmarks[i] for i in (0, 11, 12)]
        threshold = (self.CALIBRATION_MIN_VISIBILITY if self.is_calibrating
                     else self.MIN_VISIBILITY)
        if any(p.visibility is None or p.visibility < threshold
               or not all(math.isfinite(v) for v in
                          (p.x, p.y, p.z, p.visibility)) for p in key):
            self._reset_filters()
            return None, None, annotated
        h, w = frame.shape[:2]
        points = [np.array([p.x * w, p.y * h], dtype=float) for p in key]
        raw_nose, raw_l, raw_r = points
        raw_width = float(np.linalg.norm(raw_l - raw_r))
        if raw_width <= 1e-6:
            self._reset_filters()
            return None, None, annotated
        visibility = float(np.mean([p.visibility for p in key]))
        # Calibration uses unsmoothed observations: filtering can hide movement.
        raw_metrics = self._geometry(raw_nose, raw_l, raw_r, key[0].z, visibility)
        nose = self._smooth_point(raw_nose, self._prev_nose)
        left = self._smooth_point(raw_l, self._prev_l)
        right = self._smooth_point(raw_r, self._prev_r)
        self._prev_nose, self._prev_l, self._prev_r = nose, left, right
        if np.linalg.norm(left - right) <= 1e-6:
            self._reset_filters()
            return None, None, annotated
        metrics = self._apply_ema(self._geometry(
            nose, left, right, key[0].z, visibility))
        self._draw_overlay(annotated, nose, left, right, (left + right) / 2)
        if self.is_calibrating:
            self._calibration_samples.append(raw_metrics)
            self._calibration_shoulder_xs.append(float((raw_l[0] + raw_r[0]) / 2))
            return metrics, None, annotated
        return metrics, self._evaluate_posture(metrics), annotated

    def _geometry(self, nose: np.ndarray, left: np.ndarray,
                  right: np.ndarray, nose_z: float,
                  visibility: float) -> PostureMetrics:
        width = float(np.linalg.norm(left - right))
        midpoint = (left + right) / 2
        # An undirected shoulder line has the same tilt in mirrored frames.
        angle = math.degrees(math.atan2(right[1] - left[1], right[0] - left[0]))
        tilt = abs((angle + 90) % 180 - 90)
        lean = 0.0
        if self.baseline is not None:
            lean = (self.depth_weight * (width / self.baseline.shoulder_width - 1)
                    + (1 - self.depth_weight) * (self.baseline.nose_z - nose_z))
        return PostureMetrics(float(abs(nose[1] - midpoint[1]) / width),
                              width, tilt, float(nose_z), float(lean), visibility)

    def finalize_calibration(self) -> Tuple[bool, Optional[str]]:
        self.is_calibrating = False
        self.baseline = None
        if len(self._calibration_samples) < 15:
            return False, "LOW_FRAME_COUNT"
        if np.std(self._calibration_shoulder_xs) > self.motion_limit:
            return False, "RETRY"
        values = {f.name: float(np.median([
            getattr(s, f.name) for s in self._calibration_samples]))
            for f in fields(BaselineProfile)}
        if (not all(math.isfinite(v) for v in values.values())
                or values["head_drop"] <= 1e-6 or values["shoulder_width"] <= 1e-6):
            return False, "RETRY"
        self.baseline = BaselineProfile(**values)
        self._reset_filters()
        logger.info("Upright baseline calibrated from %d samples",
                    len(self._calibration_samples))
        return True, None

    def _smooth_point(self, current: np.ndarray,
                      previous: Optional[np.ndarray]) -> np.ndarray:
        if previous is None:
            return current.copy()
        return self.coord_smooth * previous + (1 - self.coord_smooth) * current

    def _apply_ema(self, raw: PostureMetrics) -> PostureMetrics:
        previous = self._smoothed_metrics
        values = {f.name: (getattr(raw, f.name) if previous is None
                          or f.name == "visibility" else
                          self.ema_beta * getattr(previous, f.name)
                          + (1 - self.ema_beta) * getattr(raw, f.name))
                  for f in fields(PostureMetrics)}
        self._smoothed_metrics = PostureMetrics(**values)
        return self._smoothed_metrics

    def _evaluate_posture(self, metrics: PostureMetrics) -> List[str]:
        if self.baseline is None:
            return []
        compression = ((self.baseline.head_drop - metrics.head_drop)
                       / self.baseline.head_drop)
        tilt = abs(metrics.shoulder_tilt_deg - self.baseline.shoulder_tilt_deg)
        if self._is_in_bad_state:
            reasons = [name for name, value, limit in (
                ("HEAD_DROP", compression, self.good_threshold),
                ("LEAN_IN", metrics.lean_in, self.good_threshold),
                ("SHOULDER_TILT", tilt, self.tilt_good)) if value >= limit]
        else:
            reasons = [name for name, value, limit in (
                ("HEAD_DROP", compression, self.bad_threshold),
                ("LEAN_IN", metrics.lean_in, self.bad_threshold),
                ("SHOULDER_TILT", tilt, self.tilt_bad)) if value > limit]
        self._is_in_bad_state = bool(reasons)
        return reasons

    def _draw_overlay(self, frame: np.ndarray, p_nose: np.ndarray,
                      p_l: np.ndarray, p_r: np.ndarray,
                      p_midpoint: np.ndarray) -> None:
        nose, left, right, midpoint = [tuple(np.rint(p).astype(int))
                                      for p in (p_nose, p_l, p_r, p_midpoint)]
        cv2.line(frame, left, right, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.line(frame, nose, midpoint, (255, 255, 0), 2, cv2.LINE_AA)
        for point in (nose, left, right):
            cv2.circle(frame, point, 5, (0, 200, 255), -1, cv2.LINE_AA)

    def close(self) -> None:
        """Release detector resources when using this class independently."""
        for detector in (self._pose, self._landmarker):
            if detector is not None:
                detector.close()
        self._pose = self._landmarker = None
