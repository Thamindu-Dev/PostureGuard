#!/usr/bin/env python3
"""
Posture Guard - Main Computer Vision & Pose Analysis Pipeline.

"""

import os
import sys
import time
import logging
from pathlib import Path
from typing import Optional, List, Union
from dotenv import load_dotenv
import cv2
import numpy as np

# Ensure pc/ and pc/src/ are on sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
if str(BASE_DIR / "src") not in sys.path:
    sys.path.insert(0, str(BASE_DIR / "src"))

# Load .env
env_path = BASE_DIR / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

from mqtt_client import PostureGuardMQTT
from src.video_stream import VideoStreamReader
from src.posture_analyzer import PostureAnalyzer, PostureMetrics

# Structured logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("PostureGuard-Pipeline")


class PostureGuardServer:
    def __init__(
        self,
        source: Optional[Union[int, str]] = None,
        show_gui: Optional[bool] = None,
    ):
        # 1. Load Configurations from environment / .env
        self.cam_stream_url = os.getenv("CAM_STREAM_URL", "").strip()
        dev_cam_raw = os.getenv("DEV_CAMERA_SOURCE", "0").strip()
        self.dev_camera_source = int(dev_cam_raw) if dev_cam_raw.isdigit() else dev_cam_raw

        # Select primary video source (CLI argument > stream URL > local webcam/file)
        if source is not None:
            self.video_source = int(source) if str(source).isdigit() else source
        else:
            self.video_source = self.cam_stream_url if self.cam_stream_url else self.dev_camera_source

        if show_gui is not None:
            self.show_gui = show_gui
        else:
            self.show_gui = os.getenv("SHOW_GUI", "true").lower() in ("true", "1", "yes")

        # Thresholds and timings (from Rulebook Section 2)
        self.calibration_duration_s = float(os.getenv("CALIBRATION_DURATION_S", "5.0"))
        self.bad_debounce_s = float(os.getenv("BAD_DEBOUNCE_S", "10.0"))
        self.sleep_timeout_s = float(os.getenv("SLEEP_TIMEOUT_S", "60.0"))
        self.heartbeat_interval_s = float(os.getenv("HEARTBEAT_INTERVAL_S", "10.0"))
        self.metrics_interval_s = float(os.getenv("METRICS_INTERVAL_S", "1.0"))

        # 2. Initialize Subsystems
        logger.info("Initializing PostureGuard Subsystems...")
        self.mqtt = PostureGuardMQTT()
        self.analyzer = PostureAnalyzer(coord_smooth_factor=0.70, metric_ema_beta=0.80)
        self.video_reader = VideoStreamReader(
            source=self.video_source,
            fallback_source=self.dev_camera_source if self.cam_stream_url else None,
        )

        # 3. State Machine Variables
        self.system_state: str = "CALIBRATING"  # CALIBRATING | ACTIVE | SLEEP
        self.current_posture: str = "UNKNOWN"    # GOOD | BAD | UNKNOWN
        self.active_reasons: List[str] = []

        self.last_seen_ts: float = time.time()
        self.bad_posture_start_ts: Optional[float] = None
        self.last_heartbeat_ts: float = 0.0
        self.last_metrics_ts: float = 0.0

        # Performance counters
        self.fps_counter = 0
        self.fps_start_time = time.time()
        self.current_fps = 0.0

        # Hook recalibration callback
        self.mqtt.on_recalibrate_callback = self.trigger_recalibration
        self._recalibration_requested = False
        self._running = False

    def trigger_recalibration(self):
        """Called asynchronously when RECALIBRATE command is received via MQTT."""
        logger.info("Recalibration command received via MQTT.")
        self._recalibration_requested = True

    def start(self):
        """Start the video ingestion, MQTT networking, and main analysis loop."""
        logger.info("Starting PostureGuard Server...")
        self.mqtt.connect_and_start()
        self.video_reader.start()
        self._running = True

        # Begin initial calibration cycle
        self._begin_calibration(reason=None)

        try:
            self._main_loop()
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received. Shutting down gracefully...")
        finally:
            self.stop()

    def stop(self):
        """Gracefully release all hardware, window, and network resources."""
        self._running = False
        logger.info("Stopping video reader and closing windows...")
        self.video_reader.stop()
        cv2.destroyAllWindows()
        logger.info("Disconnecting MQTT...")
        self.mqtt.stop()
        logger.info("PostureGuard Server stopped.")

    def _begin_calibration(self, reason: Optional[str] = None):
        """Enter CALIBRATING state and notify MQTT subscribers."""
        self.system_state = "CALIBRATING"
        self.current_posture = "UNKNOWN"
        self.active_reasons.clear()
        self.bad_posture_start_ts = None
        self.analyzer.start_calibration(duration_s=self.calibration_duration_s)

        self.mqtt.publish_status("CALIBRATING", reason=reason)
        self.mqtt.publish_posture("UNKNOWN")
        logger.info(f"State -> CALIBRATING (reason={reason or 'INITIAL'})")

    def _main_loop(self):
        """Primary processing loop."""
        while self._running:
            # Check for async recalibration requests immediately even between frames
            if self._recalibration_requested:
                self._recalibration_requested = False
                self._begin_calibration(reason="MANUAL")
                continue

            ret, frame = self.video_reader.read()
            now = time.time()

            # Handle camera frame acquisition
            if not ret or frame is None:
                time.sleep(0.01)
                continue

            # Update FPS calculation
            self.fps_counter += 1
            if now - self.fps_start_time >= 1.0:
                self.current_fps = self.fps_counter / (now - self.fps_start_time)
                self.fps_counter = 0
                self.fps_start_time = now

            # Process frame through MediaPipe and Geometry Analyzer
            metrics, bad_reasons, annotated_frame = self.analyzer.process_frame(frame)


            # State 1: CALIBRATING

            if self.system_state == "CALIBRATING":
                if metrics is not None:
                    self.last_seen_ts = now

                elapsed = now - (self.analyzer.calibration_start_time or now)
                if elapsed >= self.calibration_duration_s:
                    success, retry_reason = self.analyzer.finalize_calibration()
                    if success:
                        self.system_state = "ACTIVE"
                        self.current_posture = "GOOD"
                        self.mqtt.publish_status("ACTIVE")
                        self.mqtt.publish_posture("GOOD")
                        self.last_heartbeat_ts = now
                        logger.info("State -> ACTIVE | Posture: GOOD")
                    else:
                        # Retry calibration if motion exceeded limits (Rule 2.5)
                        self._begin_calibration(reason=retry_reason or "RETRY")


            # State 2: ACTIVE

            elif self.system_state == "ACTIVE":
                if metrics is not None:
                    self.last_seen_ts = now

                    # Evaluate posture verdict with debounce
                    if bad_reasons:
                        if self.bad_posture_start_ts is None:
                            self.bad_posture_start_ts = now

                        debounce_elapsed = now - self.bad_posture_start_ts
                        if debounce_elapsed >= self.bad_debounce_s:
                            if self.current_posture != "BAD" or set(self.active_reasons) != set(bad_reasons):
                                self.current_posture = "BAD"
                                self.active_reasons = list(bad_reasons)
                                self.mqtt.publish_posture("BAD", reason=self.active_reasons)
                                logger.info(f"Posture -> BAD ({self.active_reasons})")
                    else:
                        # Good posture resets the debounce timer immediately
                        self.bad_posture_start_ts = None
                        if self.current_posture != "GOOD":
                            self.current_posture = "GOOD"
                            self.active_reasons.clear()
                            self.mqtt.publish_posture("GOOD")
                            logger.info("Posture -> GOOD")

                    # Publish numeric telemetry metrics (T3: postureguard/metrics)
                    if now - self.last_metrics_ts >= self.metrics_interval_s:
                        self.mqtt.publish_metrics(
                            lean_in=metrics.lean_in,
                            head_drop=metrics.head_drop,
                            shoulder_tilt_deg=metrics.shoulder_tilt_deg,
                            visibility=metrics.visibility,
                            fps=self.current_fps,
                        )
                        self.last_metrics_ts = now

                else:
                    # No landmarks detected: reset slouch debounce and check for auto-sleep timeout (Rule 2.6)
                    self.bad_posture_start_ts = None
                    time_unseen = now - self.last_seen_ts
                    if time_unseen >= self.sleep_timeout_s:
                        self.system_state = "SLEEP"
                        self.current_posture = "UNKNOWN"
                        self.active_reasons.clear()
                        self.mqtt.publish_status("SLEEP")
                        self.mqtt.publish_posture("UNKNOWN")
                        logger.info(f"No user detected for {time_unseen:.0f}s. State -> SLEEP")

                # Periodic Heartbeat every 10 seconds (Rule T1/T2 Contract)
                if now - self.last_heartbeat_ts >= self.heartbeat_interval_s:
                    self.mqtt.publish_status(self.system_state)
                    self.mqtt.publish_posture(
                        self.current_posture,
                        reason=self.active_reasons if self.current_posture == "BAD" else None,
                    )
                    self.last_heartbeat_ts = now


            # State 3: SLEEP

            elif self.system_state == "SLEEP":
                if metrics is not None:
                    # User reappeared: Mandatory Re-Calibration on Wake
                    logger.info("User reappeared! Waking up and starting recalibration...")
                    self._begin_calibration(reason="WAKE")


            # Render Optional Debug GUI HUD

            if self.show_gui:
                self._render_hud(annotated_frame, metrics, now)
                cv2.imshow("PostureGuard - Pose Monitor", annotated_frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    logger.info("User requested quit via GUI ('q').")
                    break
                elif key == ord("c"):
                    logger.info("User requested calibration via GUI ('c').")
                    self._begin_calibration(reason="MANUAL")

    def _render_hud(self, frame: np.ndarray, metrics: Optional[PostureMetrics], now: float):
        """Draw HUD overlay with state, posture badge, metrics, and keyboard guides."""
        h, w = frame.shape[:2]

        # Header background banner
        cv2.rectangle(frame, (0, 0), (w, 55), (20, 20, 20), -1)

        # Status & State
        state_color = (0, 220, 255) if self.system_state == "CALIBRATING" else (
            (0, 200, 0) if self.system_state == "ACTIVE" else (128, 128, 128)
        )
        cv2.putText(
            frame,
            f"STATE: {self.system_state}",
            (15, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            state_color,
            2,
        )

        # Posture Badge
        posture_color = (0, 220, 0) if self.current_posture == "GOOD" else (
            (0, 0, 255) if self.current_posture == "BAD" else (180, 180, 180)
        )
        posture_text = f"POSTURE: {self.current_posture}"
        if self.active_reasons and self.current_posture == "BAD":
            posture_text += f" ({', '.join(self.active_reasons)})"
        cv2.putText(
            frame,
            posture_text,
            (15, 48),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.60,
            posture_color,
            2,
        )

        # FPS indicator
        cv2.putText(
            frame,
            f"FPS: {self.current_fps:.1f}",
            (w - 110, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (200, 200, 200),
            1,
        )

        # Calibration Countdown
        if self.system_state == "CALIBRATING" and self.analyzer.calibration_start_time:
            remaining = max(0.0, self.calibration_duration_s - (now - self.analyzer.calibration_start_time))
            cv2.putText(
                frame,
                f"Hold still... Calibrating: {remaining:.1f}s",
                (w // 2 - 160, h - 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 220, 255),
                2,
            )

        # Debounce Progress Bar or Sleep Countdown
        elif self.system_state == "ACTIVE":
            if self.bad_posture_start_ts is not None:
                slouch_elapsed = now - self.bad_posture_start_ts
                fraction = min(1.0, slouch_elapsed / self.bad_debounce_s)
                bar_w = int(240 * fraction)
                cv2.rectangle(frame, (15, h - 45), (15 + 240, h - 25), (60, 60, 60), -1)
                cv2.rectangle(frame, (15, h - 45), (15 + bar_w, h - 25), (0, 0, 255), -1)
                cv2.putText(
                    frame,
                    f"Slouch Debounce: {slouch_elapsed:.1f}s / {self.bad_debounce_s:.0f}s",
                    (15, h - 52),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.50,
                    (0, 100, 255),
                    1,
                )
            elif metrics is None:
                unseen = now - self.last_seen_ts
                sleep_rem = max(0.0, self.sleep_timeout_s - unseen)
                cv2.putText(
                    frame,
                    f"No person detected. Sleep in: {sleep_rem:.0f}s",
                    (15, h - 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.60,
                    (0, 165, 255),
                    2,
                )

        # Live Metrics Telemetry
        if metrics is not None:
            telemetry_text = (
                f"HeadDrop: {metrics.head_drop:.2f} | "
                f"LeanIn: {metrics.lean_in:+.2f} | "
                f"Tilt: {metrics.shoulder_tilt_deg:.1f} deg"
            )
            cv2.putText(
                frame,
                telemetry_text,
                (w - 380, h - 15),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (200, 200, 200),
                1,
            )


def main():
    import argparse
    parser = argparse.ArgumentParser(description="PostureGuard CV Pipeline")
    parser.add_argument(
        "--source", "-s",
        type=str,
        default=None,
        help="Video source: camera index (e.g. 0), stream URL, or path to MP4/AVI video file"
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help="Disable OpenCV visualization window"
    )
    args = parser.parse_args()

    server = PostureGuardServer(source=args.source, show_gui=not args.no_gui)
    server.start()


if __name__ == "__main__":
    main()
