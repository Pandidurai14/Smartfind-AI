"""Mild de-blur + quality rescue for person/face crops (no extra packages, only OpenCV + NumPy).

What it can do:   mild out-of-focus / slight motion blur  -> sharper, small crops -> upscaled.
What it cannot:   strong blur. If the information is not in the picture, no code brings it back.

Tiers used by rescue_crop():
    sharp enough            -> returned unchanged
    mildly blurry           -> upscale (if small) + Wiener de-blur + light unsharp mask
    very blurry             -> None  (skip it, same as today)
"""
import cv2
import numpy as np


def _laplacian_score(img):
    """Same measurement as ai_engine/quality.py (resize 128x256, Laplacian variance)."""
    g = cv2.cvtColor(cv2.resize(img, (128, 256)), cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def upscale_small(img, min_side=160):
    """Small crops carry little detail; enlarge them smoothly before processing."""
    h, w = img.shape[:2]
    short = min(h, w)
    if short >= min_side:
        return img
    scale = min_side / float(short)
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)


def unsharp(img, amount=0.6, sigma=1.2):
    """Classic unsharp mask: img + amount * (img - blurred)."""
    blur = cv2.GaussianBlur(img, (0, 0), sigma)
    return cv2.addWeighted(img, 1.0 + amount, blur, -amount, 0)


def _gauss_psf(shape, sigma):
    h, w = shape
    y = np.arange(h) - h // 2
    x = np.arange(w) - w // 2
    g = np.exp(-(x[None, :] ** 2 + y[:, None] ** 2) / (2.0 * sigma ** 2))
    g /= g.sum()
    return np.fft.ifftshift(g)


def wiener_deblur_gray(gray01, sigma=1.5, k=0.02):
    """Wiener de-convolution assuming a Gaussian blur of the given sigma.
    k = noise-to-signal ratio. Bigger k = safer (less noise / ringing) but less sharpening."""
    pad = int(max(8, 4 * sigma))
    padded = cv2.copyMakeBorder(gray01, pad, pad, pad, pad, cv2.BORDER_REFLECT)
    H = np.fft.fft2(_gauss_psf(padded.shape, sigma))
    G = np.fft.fft2(padded)
    F = np.conj(H) / (np.abs(H) ** 2 + k) * G
    out = np.real(np.fft.ifft2(F))[pad:-pad, pad:-pad]
    return np.clip(out, 0.0, 1.0)


def deblur(img_bgr, sigma=1.5, k=0.02, strength=1.0):
    """De-blur only the brightness channel (colours stay natural). strength 0..1 blends with the original."""
    ycc = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2YCrCb)
    y = ycc[:, :, 0].astype(np.float32) / 255.0
    restored = wiener_deblur_gray(y, sigma, k)
    y_out = (1.0 - strength) * y + strength * restored
    ycc[:, :, 0] = np.clip(y_out * 255.0, 0, 255).astype(np.uint8)
    return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2BGR)


def improve_crop(img_bgr, sigma=1.5, k=0.01, strength=0.8, sharpen_amount=0.0):
    """Upscale small crops -> Wiener de-blur (-> optional unsharp mask).
    Defaults are deliberately gentle: in tests, strong sharpening raised the sharpness number
    but made the picture LESS like the real one (noise + halos), so the unsharp mask is off."""
    out = upscale_small(img_bgr)
    out = deblur(out, sigma=sigma, k=k, strength=strength)
    if sharpen_amount > 0:
        out = unsharp(out, amount=sharpen_amount, sigma=1.0)
    return out


def rescue_crop(crop, blur_threshold=100.0, rescue_ratio=0.5, **kw):
    """Decide what to do with a crop.

    Returns (crop_or_None, status) where status is 'sharp', 'rescued' or 'too_blurry'.
    - score >= blur_threshold                       -> 'sharp'      (unchanged)
    - blur_threshold*rescue_ratio <= score < thr    -> 'rescued'    (improved copy)
    - score < blur_threshold*rescue_ratio           -> 'too_blurry' (None)
    """
    score = _laplacian_score(crop)
    if score >= blur_threshold:
        return crop, "sharp"
    if score >= blur_threshold * rescue_ratio:
        return improve_crop(crop, **kw), "rescued"
    return None, "too_blurry"


def adjust_sharpness(frame, level):
    """MANUAL sharpness for the live / video view (fast: about 4-5 ms per frame).

    level 0   = original frame (nothing changes)
    level 100 = strongest sharpening
    Uses an unsharp mask. It makes edges crisper; it cannot bring back detail that is not in the
    picture, and very high levels add halos and noise. The user moves the slider, nothing is automatic.
    (The Wiener de-blur above is too slow for whole frames: ~60 ms at 640x480.)
    """
    level = max(0, min(100, int(level)))
    if level == 0:
        return frame
    return unsharp(frame, amount=(level / 100.0) * 1.5, sigma=1.2)