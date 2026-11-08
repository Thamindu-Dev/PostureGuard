import os
import math
import time
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Tuple, Dict
import numpy as np
import mediapipe as mp

logger = logging.getLogger(__name__)


@dataclass
class PostureMetrics:
    """
    Standard interface used by main.py and telemetry publishers.
    DO NOT MODIFY FIELD NAMES.
    """
    head_drop: float            # Normalized vertical nose-to-shoulder-midpoint distance
    shoulder_width: float       # Pixel distance between left and right shoulders
    shoulder_tilt_deg: float    # Absolute shoulder tilt angle in degrees
    nose_z: float               # Raw MediaPipe Z depth coordinate
    lean_in: float              # Fused depth metric / relative apparent deviation
    visibility: float           # Average visibility of key landmarks (nose, L shoulder, R shoulder)


@dataclass
class BaselineProfile:
    """
    Calibrated baseline posture metrics for the active user.
    DO NOT MODIFY FIELD NAMES.
    """
    head_drop: float
    shoulder_width: float
    shoulder_tilt_deg: float
    nose_z: float


class PostureAnalyzer:
    """
    Posture Analysis & MediaPipe Engine Template.
    
    ASSIGNMENT FOR CV DEVELOPER:
    ----------------------------
    Implement pose extraction, geometric normalizations, calibration, and filtering
    according to Project Rules Book Section 2 (Python & CV Standards):
    
    - Rule 2.2: MediaPipe Pose model (Landmarks 0, 11, 12; visibility threshold >= 0.65).
    - Rule 2.3: Geometry & Metric Extraction:
        * Head Drop = |Y_nose - Y_shoulder_midpoint| / ||P_shoulder_left - P_shoulder_right||
        * Depth Fusion (Z-axis) = alpha * (W / W_baseline - 1) + (1 - alpha) * delta_Z_mediapipe
        * Shoulder Tilt = |arctan2(Y_right - Y_left, X_right - X_left)| * 180 / pi
    - Rule 2.4: Signal conditioning via Exponential Moving Average (EMA, beta=0.80).
    - Rule 2.5: Auto-calibration engine (5.0s window, motion rejection & median baseline).
    - Rule 2.6: Dual-threshold hysteresis (+15% to enter BAD, +8% to return to GOOD).
    """

    MIN_VISIBILITY = 0.65
    CALIBRATION_MIN_VISIBILITY = 0.80

    def __init__(
        self,
        coord_smooth_factor: float = 0.70,
        metric_ema_beta: float = 0.80,
        ema_beta: Optional[float] = None,
    ):
        """
        TODO: CV Developer
        Initialize smoothing parameters and MediaPipe Pose detector:
        - Handle both MediaPipe 0.x (mp.solutions.pose) and MediaPipe 1.x (PoseLandmarker in RunningMode.VIDEO).
        - Maintain state for previous smoothed coordinates (_prev_nose, _prev_l, _prev_r)
          to prevent skeleton jitter.
        - Initialize calibration lists and baseline storage.
        """
        if ema_beta is not None:
            metric_ema_beta = ema_beta

        self.coord_smooth = coord_smooth_factor
        self.ema_beta = metric_ema_beta

        self._prev_nose: Optional[np.ndarray] = None
        self._prev_l: Optional[np.ndarray] = None
        self._prev_r: Optional[np.ndarray] = None
        self._smoothed_metrics: Optional[PostureMetrics] = None

        self._is_in_bad_state = False

        # Calibration state variables
        self.is_calibrating = False
        self.calibration_start_time: Optional[float] = None
        self.calibration_duration_s = 5.0
        self._calibration_samples: List[PostureMetrics] = []
        self._calibration_shoulder_xs: List[float] = []
        self.baseline: Optional[BaselineProfile] = None

        # --- [TODO: Initialize MediaPipe Pose / PoseLandmarker here] ---
        pass

    def start_calibration(self, duration_s: float = 5.0):
        """
        TODO: CV Developer
        Start or restart a baseline calibration window.
        1. Set self.is_calibrating = True.
        2. Set self.calibration_start_time = time.time().
        3. Clear self._calibration_samples and self._calibration_shoulder_xs.
        4. Reset coordinate smoothing history.
        """
        self.is_calibrating = True
        self.calibration_start_time = time.time()
        self.calibration_duration_s = duration_s
        self._calibration_samples.clear()
        self._calibration_shoulder_xs.clear()
        self._smoothed_metrics = None
        self._prev_nose = None
        self._prev_l = None
        self._prev_r = None
        self._is_in_bad_state = False
        logger.info(f"Starting {duration_s:.1f}s upright posture calibration...")

    def process_frame(
        self, frame: np.ndarray
    ) -> Tuple[Optional[PostureMetrics], Optional[List[str]], np.ndarray]:
        """
        TODO: CV Developer
        Analyze an incoming video frame.
        
        Steps to implement:
        1. Convert frame from BGR to RGB.
        2. Run MediaPipe pose detection to extract landmarks.
        3. Extract Nose (index 0), Left Shoulder (index 11), Right Shoulder (index 12).
        4. Validate landmark visibility:
           - In normal mode: all 3 must have visibility >= MIN_VISIBILITY (0.65).
           - In calibration mode: visibility >= CALIBRATION_MIN_VISIBILITY (0.80).
        5. Convert normalized [0..1] coordinates to pixel coordinates.
        6. Apply point-level smoothing (self._smooth_point) on nose and shoulder points
           to eliminate visual skeleton twitching.
        7. Compute posture metrics:
           - Shoulder width W = ||P_left - P_right||
           - Midpoint M = (P_left + P_right) / 2
           - Normalized Head Drop = |Y_nose - M_y| / W
           - Shoulder Tilt angle = |atan2(Y_right - Y_left, X_right - X_left)| * 180 / pi
           - Fused Lean-in depth metric relative to baseline
        8. Apply EMA smoothing on raw metrics (self._apply_ema).
        9. Draw skeleton overlay on annotated_frame (self._draw_overlay).
        10. If calibrating:
            - Store raw metrics and shoulder midpoint X for motion variance check.
            - Return (smoothed_metrics, None, annotated_frame).
        11. If active:
            - Evaluate metrics against baseline (self._evaluate_posture).
            - Return (smoothed_metrics, bad_reasons, annotated_frame).
        """
        annotated_frame = frame.copy()
        # --- [YOUR CODE HERE] ---
        return None, None, annotated_frame

    def finalize_calibration(self) -> Tuple[bool, Optional[str]]:
        """
        TODO: CV Developer
        Evaluate gathered calibration samples (Rule 2.5):
        1. Set self.is_calibrating = False.
        2. Ensure at least 15 valid samples were collected; if not, return (False, "LOW_FRAME_COUNT").
        3. Check motion stability: standard deviation of shoulder midpoint X during calibration.
           If std > 20.0 px, user was moving: return (False, "RETRY").
        4. Compute robust median values for:
           - head_drop = median(collected_head_drop)
           - shoulder_width = median(collected_shoulder_width)
           - shoulder_tilt_deg = median(collected_shoulder_tilt_deg)
           - nose_z = median(collected_nose_z)
        5. Store in self.baseline = BaselineProfile(...)
        6. Return (True, None).
        """
        self.is_calibrating = False
        # --- [YOUR CODE HERE] ---
        return False, "NOT_IMPLEMENTED"

    def _smooth_point(self, current: np.ndarray, previous: Optional[np.ndarray]) -> np.ndarray:
        """
        TODO: CV Developer
        Smooth coordinate using EMA:
        smoothed = factor * previous + (1.0 - factor) * current
        """
        if previous is None:
            return current
        return self.coord_smooth * previous + (1.0 - self.coord_smooth) * current

    def _apply_ema(self, raw: PostureMetrics) -> PostureMetrics:
        """
        TODO: CV Developer
        Apply Exponential Moving Average smoothing on numeric metrics (Rule 2.4):
        S_t = beta * S_{t-1} + (1.0 - beta) * raw
        """
        # --- [YOUR CODE HERE] ---
        return raw

    def _evaluate_posture(self, metrics: PostureMetrics) -> List[str]:
        """
        TODO: CV Developer
        Compare smoothed metrics against self.baseline with dual-threshold hysteresis (Rule 2.4 & 2.6):
        - If NOT currently in bad state:
            * Trigger 'HEAD_DROP' if (baseline.head_drop - metrics.head_drop) / baseline.head_drop > 0.15 (+15%)
            * Trigger 'LEAN_IN' if metrics.lean_in > 0.15 (+15%)
            * Trigger 'SHOULDER_TILT' if |metrics.shoulder_tilt_deg - baseline.shoulder_tilt_deg| > 10.0 deg
        - If currently in bad state:
            * Recover back to GOOD only when all deviations drop below +8% (0.08) and tilt < 5.0 deg.
        
        Returns:
            List of active violation reasons (e.g. ['HEAD_DROP']), or [] if GOOD.
        """
        # --- [YOUR CODE HERE] ---
        return []

    def _draw_overlay(self, frame, p_nose, p_l, p_r, p_midpoint):
        """
        TODO: CV Developer
        Draw visual skeleton lines and circles on frame using OpenCV:
        - Line between left and right shoulders (e.g. yellow)
        - Vector line between nose and shoulder midpoint (e.g. cyan/orange)
        - Circles at nose and shoulder positions
        """
        # --- [YOUR CODE HERE] ---
        pass
