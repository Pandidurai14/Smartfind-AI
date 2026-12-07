"""Low-light enhancement for the live camera frame (software brightening).

Use it on the WHOLE frame right after reading it from the camera, so that
YOLO, the face engine AND the video display all get the brighter picture.
"""
import math

import cv2
import numpy as np

_LUT_CACHE = {}
_CLAHE = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))


def _gamma_lut(gamma):
    """Lookup table for out = 255 * (in/255) ** (1/gamma). gamma > 1 brightens."""
    key = round(gamma, 2)
    if key not in _LUT_CACHE:
        inv = 1.0 / key
        _LUT_CACHE[key] = np.array([((i / 255.0) ** inv) * 255.0 for i in range(256)], dtype=np.uint8)
    return _LUT_CACHE[key]


def frame_brightness(frame):
    """Mean brightness 0-255 (cheap: uses a small copy)."""
    small = cv2.resize(frame, (64, 48), interpolation=cv2.INTER_AREA)
    return float(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).mean())


def enhance_low_light(frame, dark_below=90.0, target_mean=105.0, max_gamma=3.0):
    """Brighten a dark BGR frame.

    Returns (frame_out, mean_before, was_enhanced).
    - Bright enough frames (mean >= dark_below) are returned unchanged and untouched.
    - Dark frames: auto gamma (pushes the mean towards target_mean, capped at max_gamma),
      then CLAHE on the L channel for local contrast, then a very light blur to calm the noise.
    """
    mean = frame_brightness(frame)
    if mean >= dark_below:
        return frame, mean, False

    m = max(mean, 1.0)
    gamma = math.log(m / 255.0) / math.log(target_mean / 255.0)
    gamma = min(max(gamma, 1.0), max_gamma)

    out = cv2.LUT(frame, _gamma_lut(gamma))

    lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB)
    lab[:, :, 0] = _CLAHE.apply(lab[:, :, 0])
    out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    if gamma > 1.8:                       # very dark = very noisy
        out = cv2.GaussianBlur(out, (3, 3), 0)
    return out, mean, True


def adjust_brightness(frame, level):
    """MANUAL brightness for the live view.

    level 0   = original frame (nothing changes)
    level 100 = maximum boost
    The user moves a slider; nothing happens automatically.
    """
    level = max(0, min(100, int(level)))
    if level == 0:
        return frame
    gamma = 1.0 + (level / 100.0) * 2.0           # 1.0 .. 3.0
    out = cv2.LUT(frame, _gamma_lut(gamma))
    if level >= 30:                                # add contrast once the boost is strong
        lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB)
        lab[:, :, 0] = _CLAHE.apply(lab[:, :, 0])
        out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    if level >= 70:                                # strong boost = more noise, calm it a little
        out = cv2.GaussianBlur(out, (3, 3), 0)
    return out