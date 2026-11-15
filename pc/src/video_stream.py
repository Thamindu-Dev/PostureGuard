"""Background camera ingestion with a single fresh-frame slot."""
import logging
import os
import threading
import time
from typing import Optional, Tuple, Union

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class VideoStreamReader:
    """Keep capture I/O off the processing thread; never queue old frames."""

    def __init__(self, source: Union[int, str],
                 fallback_source: Optional[int] = 0) -> None:
        self.primary_source = int(source) if str(source).isdigit() else source
        self.fallback_source = fallback_source
        self.active_source = self.primary_source
        self._cap: Optional[cv2.VideoCapture] = None
        self._latest_frame: Optional[np.ndarray] = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._last_successful_read = time.monotonic()
        self._consecutive_failures = 0
        self._stall_s = float(os.getenv("VIDEO_STALL_S", "3.0"))
        if not np.isfinite(self._stall_s) or self._stall_s < 3:
            raise ValueError("VIDEO_STALL_S must be finite and >= 3 seconds")
        self._file_fps = 30.0

    def start(self) -> "VideoStreamReader":
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop_event.clear()
        self._running = True
        self._thread = threading.Thread(target=self._worker,
                                        name="VideoStreamWorker", daemon=True)
        self._thread.start()
        return self

    def _release_capture(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        with self._lock:
            self._latest_frame = None

    def _open_capture(self) -> bool:
        self._release_capture()
        sources = [self.primary_source]
        if self.fallback_source is not None and self.fallback_source != self.primary_source:
            sources.append(self.fallback_source)
        for source in sources:
            cap = None
            try:
                if isinstance(source, str) and source.lower().startswith(
                        ("http://", "https://", "rtsp://")):
                    # FFmpeg accepts these only at open time. A read must return
                    # within the stall deadline, even if the network is silent.
                    cap = cv2.VideoCapture(source, cv2.CAP_FFMPEG, [
                        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 3000,
                        cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000])
                else:
                    cap = cv2.VideoCapture(source)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    if fps and fps > 0 and np.isfinite(fps):
                        self._file_fps = fps
                    self._cap = cap
                    self.active_source = source
                    self._last_successful_read = time.monotonic()
                    logger.info("Camera connected (%s)",
                                "primary" if source == self.primary_source else "fallback")
                    return True
            except cv2.error:
                logger.warning("Camera open failed", exc_info=True)
            if cap is not None:
                cap.release()
            logger.warning("Unable to open %s camera",
                           "primary" if source == self.primary_source else "fallback")
        return False

    def _worker(self) -> None:
        backoff = 1.0
        try:
            while not self._stop_event.is_set():
                if self._cap is None:
                    if not self._open_capture():
                        if self._stop_event.wait(backoff):
                            break
                        backoff = min(backoff * 2, 10.0)
                        continue
                ok, frame = False, None
                is_file = isinstance(self.active_source, str) and os.path.isfile(self.active_source)
                try:
                    if self._cap.grab():
                        ok, frame = self._cap.retrieve()
                    elif is_file:
                        # Auto-loop video file for continuous testing
                        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        if self._cap.grab():
                            ok, frame = self._cap.retrieve()
                except cv2.error:
                    logger.warning("Camera acquisition failed", exc_info=True)
                now = time.monotonic()
                if ok and frame is not None and frame.size:
                    with self._lock:
                        self._latest_frame = frame.copy()
                        self._last_successful_read = now
                    self._consecutive_failures = 0
                    backoff = 1.0
                else:
                    self._consecutive_failures += 1
                    if now - self._last_successful_read >= self._stall_s:
                        logger.warning("Camera stalled; reconnecting in %.1fs", backoff)
                        self._release_capture()
                        if self._stop_event.wait(backoff):
                            break
                        backoff = min(backoff * 2, 10.0)
                sleep_s = (1.0 / self._file_fps) if is_file else 0.005
                self._stop_event.wait(sleep_s)
        finally:
            self._release_capture()
            self._running = False

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        with self._lock:
            if (self._latest_frame is None
                    or time.monotonic() - self._last_successful_read >= self._stall_s):
                self._latest_frame = None
                return False, None
            frame = self._latest_frame.copy()
            # Consume once: reprocessing a cached image can fabricate calibration
            # samples, presence and debounce time after the camera disconnects.
            self._latest_frame = None
            return True, frame

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=7.0)
            if self._thread.is_alive():
                logger.warning("Camera backend still blocked; worker will release on return")
        self._running = False
        # Only the worker releases capture: cross-thread release can crash OpenCV.
        with self._lock:
            self._latest_frame = None
