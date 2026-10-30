import cv2
import time
import logging
import threading
from typing import Optional, Tuple, Union
import numpy as np

logger = logging.getLogger(__name__)


class VideoStreamReader:
    """
    Video Ingestion Engine Template.
    
    ASSIGNMENT FOR CV DEVELOPER:
    ----------------------------
    Implement a non-blocking background video capture reader adhering to:
    - Rule 2.1 in `docs/03_Project_Rules_Book.md`.
    - Single-element buffer holding only the latest frame (drop stale frames).
    - Auto-reconnection with exponential backoff if frame acquisition stalls for >= 3s.
    - Fallback support from network MJPEG stream to local webcam (DEV_CAMERA_SOURCE).
    """

    def __init__(self, source: Union[int, str], fallback_source: Optional[int] = 0):
        """
        Initialize video capture stream.
        
        Args:
            source: Primary camera source (ESP32-CAM HTTP URL string or camera index).
            fallback_source: Local webcam fallback device index (default: 0).
        """
        self.primary_source = source
        self.fallback_source = fallback_source
        self.active_source = source

        self._cap: Optional[cv2.VideoCapture] = None
        self._latest_frame: Optional[np.ndarray] = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

        self._last_successful_read = time.time()
        self._consecutive_failures = 0

    def start(self) -> "VideoStreamReader":
        """
        TODO: CV Developer
        1. Set self._running = True.
        2. Call self._open_capture() to open the active camera stream.
        3. Launch self._worker as a background daemon thread.
        4. Return self.
        """
        self._running = True
        self._open_capture()
        self._thread = threading.Thread(target=self._worker, name="VideoStreamWorker", daemon=True)
        self._thread.start()
        logger.info(f"Video stream reader started on source: {self.active_source}")
        return self

    def _open_capture(self) -> bool:
        """
        TODO: CV Developer
        1. Release any previously opened cv2.VideoCapture instance.
        2. Initialize cv2.VideoCapture with self.active_source.
        3. Set cv2.CAP_PROP_BUFFERSIZE to 1 to prevent driver-level frame queueing.
        4. If primary source fails to open and fallback_source is provided, switch to fallback.
        5. Return True if successfully opened, False otherwise.
        """
        # --- [YOUR CODE HERE] ---
        pass

    def _worker(self):
        """
        TODO: CV Developer
        Continuous ingestion loop running in background thread:
        1. While self._running:
           a. If capture is not opened, attempt reconnect with exponential backoff.
           b. Use self._cap.grab() and self._cap.retrieve() to read the latest frame.
           c. Store the latest frame in self._latest_frame under threading.Lock.
           d. Check if no frame has arrived for >= 3.0 seconds (Rule 2.1);
              if stalled, trigger reconnect with exponential backoff (1s, 2s, 4s, max 10s).
           e. Add a tiny sleep (e.g. 5ms) to prevent CPU hogging.
        """
        # --- [YOUR CODE HERE] ---
        pass

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        """
        TODO: CV Developer
        Thread-safe retrieval of the single most recent frame.
        
        Returns:
            (True, frame_copy) if frame is available, (False, None) otherwise.
        """
        with self._lock:
            if self._latest_frame is not None:
                return True, self._latest_frame.copy()
            return False, None

    def stop(self):
        """
        TODO: CV Developer
        Stop the background thread and safely release cv2.VideoCapture resources.
        """
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        if self._cap:
            self._cap.release()
            self._cap = None
        logger.info("Video stream reader stopped.")
