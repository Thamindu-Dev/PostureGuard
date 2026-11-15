# PostureGuard Test Videos

Place your offline video recordings (.mp4, .avi, .mkv) in this directory for testing the computer vision pipeline without a physical webcam.

---

## Recommended Test Scenarios

1. **`good_posture.mp4`** (10–15s):
   - User sitting upright, head straight, shoulders relaxed and level.
   - Used to verify initial 5-second calibration and `GOOD` posture verdict.

2. **`bad_head_drop.mp4`** (15–20s):
   - User sitting upright for 5s (calibration), then dropping head forward/down (e.g. looking at a phone or hunching down).
   - Used to verify `HEAD_DROP` detection and 10-second debounce alert.

3. **`bad_lean_in.mp4`** (15–20s):
   - User sitting upright for 5s (calibration), then leaning torso forward towards the monitor screen.
   - Used to verify `LEAN_IN` depth fusion detection.

4. **`bad_shoulder_tilt.mp4`** (15–20s):
   - User tilting shoulders laterally to one side (> 10°).
   - Used to verify `SHOULDER_TILT` detection.

---

## How to Run With a Test Video

From the project root directory, run:

```bash
# Using CLI argument (auto-loops video at native 30 FPS):
python pc/main.py --source tests/videos/good_posture.mp4

# Or short flag:
python pc/main.py -s tests/videos/bad_head_drop.mp4

# Headless mode (no OpenCV window, runs purely in terminal / MQTT):
python pc/main.py -s tests/videos/good_posture.mp4 --no-gui
```

---

## Tips for Recording Test Clips
- **Resolution**: 720p (1280x720) or 1080p (1920x1080) at 30 FPS.
- **Lighting**: Adequate room lighting with head, neck, and shoulders clearly visible in frame.
- **Distance**: User seated 50cm – 80cm in front of the camera (standard desk setup).
- **Format**: `.mp4` (H.264 video codec).

