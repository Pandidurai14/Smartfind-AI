"""OSNet person Re-Identification (body appearance embedding) via ONNX Runtime.

Why: when the face is hidden or the tracker ID changes, the body (clothes, build)
can still say "this looks like the person we identified earlier".

Needs only onnxruntime (already in requirements). If the model file is missing,
the engine disables itself and the rest of the app keeps working.
"""
import os

import cv2
import numpy as np
import onnxruntime as ort

from config import REID_MODEL_PATH


class ReIDEngine:
    MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

    def __init__(self, model_path=None):
        self.model_path = model_path or REID_MODEL_PATH
        self.input_w, self.input_h = 128, 256   # OSNet default: width 128, height 256
        self.session = None
        self.input_name = None

        if not os.path.isfile(self.model_path):
            print(f"[ReID] Model not found: {self.model_path}  -> ReID disabled")
            return
        try:
            available = ort.get_available_providers()
            providers = (["CUDAExecutionProvider", "CPUExecutionProvider"]
                         if "CUDAExecutionProvider" in available else ["CPUExecutionProvider"])
            self.session = ort.InferenceSession(self.model_path, providers=providers)
            inp = self.session.get_inputs()[0]
            self.input_name = inp.name
            shape = inp.shape  # [N, 3, H, W]; dynamic dims are str/None
            if len(shape) == 4 and isinstance(shape[2], int) and isinstance(shape[3], int):
                self.input_h, self.input_w = shape[2], shape[3]
            print(f"[ReID] Loaded {os.path.basename(self.model_path)} "
                  f"(input {self.input_w}x{self.input_h}, {self.session.get_providers()[0]})")
        except Exception as e:
            print(f"[ReID] Failed to load model: {e}  -> ReID disabled")
            self.session = None

    @property
    def is_ready(self):
        return self.session is not None

    def _preprocess(self, bgr):
        img = cv2.resize(bgr, (self.input_w, self.input_h), interpolation=cv2.INTER_LINEAR)
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        img = (img - self.MEAN) / self.STD
        return np.transpose(img, (2, 0, 1))          # HWC -> CHW

    def get_embedding(self, person_crop):
        """BGR person crop -> L2-normalised 1-D embedding, or None.
        Pass the RAW crop (no CLAHE / sharpening)."""
        if not self.is_ready or person_crop is None or person_crop.size == 0:
            return None
        h, w = person_crop.shape[:2]
        if h < 48 or w < 24:                          # too small to describe a body
            return None
        try:
            batch = self._preprocess(person_crop)[None, ...].astype(np.float32)
            out = self.session.run(None, {self.input_name: batch})[0]
            emb = np.asarray(out, dtype=np.float32).reshape(-1)
            norm = np.linalg.norm(emb)
            return emb / norm if norm > 0 else None
        except Exception as e:
            print(f"[ReID] Embedding error: {e}")
            return None

    @staticmethod
    def compare(emb_a, emb_b):
        """Cosine similarity as 0-100 (same scale as the face score)."""
        if emb_a is None or emb_b is None:
            return 0.0
        denom = np.linalg.norm(emb_a) * np.linalg.norm(emb_b)
        if denom == 0:
            return 0.0
        return round(max(0.0, float(np.dot(emb_a, emb_b) / denom)) * 100.0, 2)

    @staticmethod
    def blend(old, new, alpha=0.3):
        """Moving average of the target's body embedding (keeps it stable)."""
        if old is None:
            return new
        if new is None:
            return old
        mixed = (1.0 - alpha) * old + alpha * new
        norm = np.linalg.norm(mixed)
        return mixed / norm if norm > 0 else old