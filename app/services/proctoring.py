"""CameraSecure OpenCV proctoring and cheat-detection service."""

from __future__ import annotations

import base64
import json
import math
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flask import current_app

from app.extensions import db
from app.models import Attempt, ProctorEvent, ProctorSession, Quiz, QuizProctorPolicy

cv2: Any = None
np: Any = None


def _ensure_vision_libs() -> None:
    """Lazily import heavy OpenCV and NumPy libraries only when frame processing runs."""
    global cv2, np
    if cv2 is None:
        import cv2 as _cv2

        cv2 = _cv2
    if np is None:
        import numpy as _np

        np = _np

MAX_FRAME_BYTES = 2 * 1024 * 1024
TARGET_ANALYSIS_WIDTH = 480

SEVERITY_PENALTIES = {
    "mobile_phone": 35,
    "multiple_faces": 18,
    "camera_obstructed": 14,
    "static_frame": 12,
    "no_face": 10,
    "tab_switch": 8,
    "window_blur": 7,
    "fullscreen_exit": 7,
    "looking_away": 6,
    "head_turned": 6,
    "copy_paste": 6,
    "camera_denied": 12,
    "low_light": 2,
}

EVENT_LABELS = {
    "session_started": "CameraSecure session initialized",
    "session_submitted": "Assessment submitted",
    "mobile_phone": "Mobile phone or external device detected",
    "no_face": "No face detected in frame",
    "multiple_faces": "Multiple faces detected",
    "looking_away": "Head tilted sharply downward",
    "head_turned": "Head turned away from screen",
    "camera_obstructed": "Camera lens obstructed or dark",
    "low_light": "Low room lighting",
    "static_frame": "Frozen or static camera feed",
    "tab_switch": "Switched browser tab",
    "window_blur": "Browser window lost focus",
    "fullscreen_exit": "Exited fullscreen mode",
    "copy_paste": "Clipboard or shortcut attempt",
    "camera_denied": "Camera permission denied or unavailable",
}

SMOOTH_STREAK_THRESHOLDS = {
    "mobile_phone": 2,
    "multiple_faces": 2,
    "camera_obstructed": 3,
    "no_face": 4,
    "looking_away": 4,
    "head_turned": 4,
    "low_light": 5,
    "static_frame": 12,
}

EVENT_COOLDOWN_SECONDS = {
    "mobile_phone": 5.0,
    "multiple_faces": 8.0,
    "camera_obstructed": 10.0,
    "no_face": 12.0,
    "looking_away": 12.0,
    "head_turned": 12.0,
    "low_light": 30.0,
    "static_frame": 20.0,
    "tab_switch": 4.0,
    "window_blur": 5.0,
    "fullscreen_exit": 5.0,
    "copy_paste": 5.0,
    "camera_denied": 30.0,
}

# Confirmation-pending states prevent single-frame jitter or normal eye movement from penalizing users.
SMOOTH_PENDING_MESSAGES = {
    "mobile_phone": "Mobile device suspected — keep phones away from the exam.",
    "no_face": "Face briefly out of view — keep your head in frame.",
    "looking_away": "Head appears tilted sharply down — raise your head toward the screen.",
    "head_turned": "Head appears turned sideways — face the screen.",
    "camera_obstructed": "Camera view looks dark — checking feed.",
    "low_light": "Lighting appears dim — consider brightening your space.",
    "static_frame": "Checking camera motion.",
}


@dataclass
class FrameAnalysis:
    """Structured result of running OpenCV analysis on one webcam frame."""

    status: str
    message: str
    severity: str = "info"
    confidence: float = 0.9
    face_count: int = 0
    eye_count: int = 0
    faces: list[dict[str, float]] = field(default_factory=list)
    mean_luma: float = 0.0
    contrast: float = 0.0
    sharpness: float = 0.0
    motion_score: float = 10.0
    yaw_ratio: float = 0.0
    pitch_ratio: float = 0.5
    direction: str | None = None
    event_type: str | None = None
    annotated_boxes: list[tuple[int, int, int, int, str]] = field(default_factory=list)
    landmarks: list[tuple[int, int]] = field(default_factory=list)

    def to_metrics(self) -> dict[str, Any]:
        return {
            "face_count": self.face_count,
            "eye_count": self.eye_count,
            "mean_luma": round(self.mean_luma, 1),
            "contrast": round(self.contrast, 1),
            "sharpness": round(self.sharpness, 1),
            "motion_score": round(self.motion_score, 2),
            "yaw_ratio": round(self.yaw_ratio, 3),
            "pitch_ratio": round(self.pitch_ratio, 3),
            "direction": self.direction,
        }


@dataclass
class _AttemptTracker:
    """In-memory temporal smoother per active attempt to eliminate flicker."""

    streaks: dict[str, int] = field(default_factory=dict)
    last_logged_at: dict[str, float] = field(default_factory=dict)
    prev_thumb: np.ndarray | None = None
    smooth_cx: float | None = None
    smooth_cy: float | None = None
    smooth_yaw: float | None = None
    smooth_pitch: float | None = None
    baseline_yaw: float | None = None
    baseline_pitch: float | None = None
    recent_statuses: deque[str] = field(default_factory=lambda: deque(maxlen=6))
    last_touched: float = field(default_factory=time.monotonic)


class _DetectorRegistry:
    """Thread-safe lazy loader for OpenCV YuNet, YOLOv8n phone detector, and Haar fallbacks."""

    COCO_CELL_PHONE_CLASS_ID = 67

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._yunet_lock = threading.Lock()
        self._yolo_lock = threading.Lock()
        self._loaded = False
        self._yunet: Any = None
        self._yunet_size: tuple[int, int] | None = None
        self._yolo_session: Any = None
        self._yolo_input_name: str | None = None
        self._yolo_output_name: str | None = None
        self.frontal_face: Any = None
        self.profile_face: Any = None
        self.eye: Any = None

    @staticmethod
    def _find_cascade(filename: str) -> str | None:
        _ensure_vision_libs()
        candidates: list[Path] = []
        haar_dir = getattr(getattr(cv2, "data", None), "haarcascades", None)
        if haar_dir:
            candidates.append(Path(haar_dir) / filename)
        cv2_dir = Path(cv2.__file__).resolve().parent
        candidates.append(cv2_dir / "data" / filename)
        candidates.append(Path(__file__).resolve().parent / "cascades" / filename)
        for path in candidates:
            if path.is_file():
                return str(path)
        return None

    @staticmethod
    def _find_model(filename: str) -> str | None:
        model_path = Path(__file__).resolve().parent / "models" / filename
        return str(model_path) if model_path.is_file() else None

    def ensure_loaded(self) -> None:
        _ensure_vision_libs()
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            yunet_path = self._find_model("face_detection_yunet_2023mar.onnx")
            if yunet_path and hasattr(cv2, "FaceDetectorYN_create"):
                try:
                    self._yunet = cv2.FaceDetectorYN_create(
                        yunet_path,
                        "",
                        (320, 240),
                        0.55,
                        0.3,
                        10,
                        cv2.dnn.DNN_BACKEND_OPENCV,
                        cv2.dnn.DNN_TARGET_CPU,
                    )
                    self._yunet_size = (320, 240)
                except Exception:
                    self._yunet = None

            yolo_path = self._find_model("yolov8n.onnx")
            if yolo_path:
                try:
                    import onnxruntime as ort

                    sess = ort.InferenceSession(yolo_path, providers=["CPUExecutionProvider"])
                    self._yolo_session = sess
                    self._yolo_input_name = sess.get_inputs()[0].name
                    self._yolo_output_name = sess.get_outputs()[0].name
                except Exception:
                    self._yolo_session = None

            if hasattr(cv2, "CascadeClassifier"):
                frontal_path = self._find_cascade("haarcascade_frontalface_default.xml")
                profile_path = self._find_cascade("haarcascade_profileface.xml")
                eye_path = self._find_cascade("haarcascade_eye_tree_eyeglasses.xml") or self._find_cascade(
                    "haarcascade_eye.xml"
                )
                if frontal_path:
                    clf = cv2.CascadeClassifier(frontal_path)
                    if not clf.empty():
                        self.frontal_face = clf
                if profile_path:
                    clf = cv2.CascadeClassifier(profile_path)
                    if not clf.empty():
                        self.profile_face = clf
                if eye_path:
                    clf = cv2.CascadeClassifier(eye_path)
                    if not clf.empty():
                        self.eye = clf
            self._loaded = True

    def detect_mobile_phones_yolo(
        self,
        bgr_frame: np.ndarray,
        conf_thresh: float = 0.35,
    ) -> list[tuple[tuple[int, int, int, int], float]]:
        """Detect mobile phones (COCO class 67) using YOLOv8n ONNX via CPU inference."""
        self.ensure_loaded()
        if self._yolo_session is None or self._yolo_input_name is None or self._yolo_output_name is None:
            return []

        height, width = bgr_frame.shape[:2]
        if height <= 0 or width <= 0:
            return []

        target = 640
        scale = min(target / float(width), target / float(height))
        new_w = max(1, int(round(width * scale)))
        new_h = max(1, int(round(height * scale)))
        resized = cv2.resize(bgr_frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

        pad_x = (target - new_w) // 2
        pad_y = (target - new_h) // 2
        canvas = cv2.copyMakeBorder(
            resized,
            pad_y,
            target - new_h - pad_y,
            pad_x,
            target - new_w - pad_x,
            cv2.BORDER_CONSTANT,
            value=(114, 114, 114),
        )
        blob = cv2.dnn.blobFromImage(canvas, 1.0 / 255.0, (target, target), swapRB=True, crop=False)

        with self._yolo_lock:
            raw_out = self._yolo_session.run([self._yolo_output_name], {self._yolo_input_name: blob})[0]

        preds = raw_out[0].T  # (8400, 84)
        phone_col = 4 + self.COCO_CELL_PHONE_CLASS_ID
        if preds.shape[1] <= phone_col:
            return []

        scores = preds[:, phone_col]
        mask = scores >= conf_thresh
        if not np.any(mask):
            return []

        filtered = preds[mask]
        filtered_scores = scores[mask]

        boxes: list[list[int]] = []
        confs: list[float] = []
        for row, score in zip(filtered, filtered_scores):
            cx, cy, bw, bh = float(row[0]), float(row[1]), float(row[2]), float(row[3])
            x1 = int(round(((cx - bw * 0.5) - pad_x) / scale))
            y1 = int(round(((cy - bh * 0.5) - pad_y) / scale))
            w_orig = int(round(bw / scale))
            h_orig = int(round(bh / scale))
            x1 = max(0, min(x1, width - 1))
            y1 = max(0, min(y1, height - 1))
            w_orig = max(1, min(w_orig, width - x1))
            h_orig = max(1, min(h_orig, height - y1))
            boxes.append([x1, y1, w_orig, h_orig])
            confs.append(float(score))

        if not boxes:
            return []

        indices = cv2.dnn.NMSBoxes(boxes, confs, conf_thresh, 0.45)
        if len(indices) == 0:
            return []

        flat_idx = indices.flatten().tolist() if hasattr(indices, "flatten") else list(indices)
        results = [(tuple(boxes[i]), confs[i]) for i in flat_idx]
        results.sort(key=lambda item: item[1], reverse=True)
        return results

    def detect_yunet(self, bgr_frame: np.ndarray) -> list[dict[str, Any]]:
        """Run OpenCV FaceDetectorYN (YuNet) returning bounding boxes + 5 facial landmarks."""
        self.ensure_loaded()
        if self._yunet is None:
            return []
        height, width = bgr_frame.shape[:2]
        with self._yunet_lock:
            if self._yunet_size != (width, height):
                self._yunet.setInputSize((width, height))
                self._yunet_size = (width, height)
            _, raw_faces = self._yunet.detect(bgr_frame)
        if raw_faces is None or len(raw_faces) == 0:
            return []
        results: list[dict[str, Any]] = []
        for row in raw_faces:
            x, y, w, h = int(round(row[0])), int(round(row[1])), int(round(row[2])), int(round(row[3]))
            x = max(0, x)
            y = max(0, y)
            w = max(1, min(w, width - x))
            h = max(1, min(h, height - y))
            results.append(
                {
                    "box": (x, y, w, h),
                    "score": float(row[14]) if len(row) > 14 else 0.9,
                    "right_eye": (float(row[4]), float(row[5])),
                    "left_eye": (float(row[6]), float(row[7])),
                    "nose": (float(row[8]), float(row[9])),
                    "mouth_right": (float(row[10]), float(row[11])),
                    "mouth_left": (float(row[12]), float(row[13])),
                }
            )
        return results


_DETECTORS = _DetectorRegistry()
_TRACKERS_LOCK = threading.Lock()
_TRACKERS: dict[int, _AttemptTracker] = {}


def _get_tracker(attempt_id: int) -> _AttemptTracker:
    now = time.monotonic()
    with _TRACKERS_LOCK:
        if len(_TRACKERS) > 512:
            stale = [aid for aid, tr in _TRACKERS.items() if now - tr.last_touched > 3600]
            for aid in stale:
                _TRACKERS.pop(aid, None)
        tracker = _TRACKERS.get(attempt_id)
        if tracker is None:
            tracker = _AttemptTracker()
            _TRACKERS[attempt_id] = tracker
        tracker.last_touched = now
        return tracker


def clear_attempt_tracker(attempt_id: int) -> None:
    """Release in-memory smoothing state when an attempt concludes."""
    with _TRACKERS_LOCK:
        _TRACKERS.pop(attempt_id, None)


def decode_base64_frame(frame_data: str) -> np.ndarray:
    """Decode a base64 image string (or data URL) into an OpenCV BGR image."""
    _ensure_vision_libs()
    if not frame_data or not isinstance(frame_data, str):
        raise ValueError("Missing camera frame payload.")
    payload = frame_data.strip()
    if "," in payload and payload.lower().startswith("data:image/"):
        payload = payload.split(",", 1)[1]
    if len(payload) > MAX_FRAME_BYTES * 2:
        raise ValueError("Camera frame exceeds maximum allowed size.")
    try:
        raw = base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise ValueError("Invalid base64 image encoding.") from exc
    if not raw or len(raw) > MAX_FRAME_BYTES:
        raise ValueError("Camera frame payload size is invalid.")
    arr = np.frombuffer(raw, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise ValueError("Unable to decode camera image.")
    return _resize_for_analysis(image)


def _resize_for_analysis(image: np.ndarray) -> np.ndarray:
    _ensure_vision_libs()
    height, width = image.shape[:2]
    if width <= TARGET_ANALYSIS_WIDTH or width == 0:
        return image
    scale = TARGET_ANALYSIS_WIDTH / float(width)
    new_h = max(1, int(round(height * scale)))
    return cv2.resize(image, (TARGET_ANALYSIS_WIDTH, new_h), interpolation=cv2.INTER_AREA)


def _iou(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    x1 = max(ax, bx)
    y1 = max(ay, by)
    x2 = min(ax + aw, bx + bw)
    y2 = min(ay + ah, by + bh)
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    if inter <= 0:
        return 0.0
    union = aw * ah + bw * bh - inter
    return inter / float(union) if union > 0 else 0.0


def _merge_overlapping_boxes(
    boxes: list[tuple[int, int, int, int]],
    iou_thresh: float = 0.35,
) -> list[tuple[int, int, int, int]]:
    if len(boxes) <= 1:
        return boxes
    ordered = sorted(boxes, key=lambda b: b[2] * b[3], reverse=True)
    kept: list[tuple[int, int, int, int]] = []
    for box in ordered:
        if all(_iou(box, existing) <= iou_thresh for existing in kept):
            kept.append(box)
    return kept


def _estimate_pose_from_landmarks(face: dict[str, Any]) -> tuple[float, float]:
    """Compute horizontal yaw and vertical pitch ratios from YuNet 5-point landmarks."""
    rx, ry = face["right_eye"]
    lx, ly = face["left_eye"]
    nx, ny = face["nose"]
    mrx, mry = face["mouth_right"]
    mlx, mly = face["mouth_left"]

    eye_mid_x = (rx + lx) * 0.5
    eye_mid_y = (ry + ly) * 0.5
    eye_dist = math.hypot(lx - rx, ly - ry)
    mouth_mid_y = (mry + mly) * 0.5

    yaw_ratio = (nx - eye_mid_x) / max(eye_dist, 1.0)
    vertical_span = max(mouth_mid_y - eye_mid_y, 1.0)
    pitch_ratio = (ny - eye_mid_y) / vertical_span
    return yaw_ratio, pitch_ratio


def _enhance_bgr_for_detection(frame: np.ndarray) -> np.ndarray:
    """Apply subtle CLAHE luminance normalization in LAB space for low-light robustness."""
    _ensure_vision_libs()
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_eq = clahe.apply(l_chan)
    merged = cv2.merge((l_eq, a_chan, b_chan))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def _detect_mobile_device(
    gray: np.ndarray,
    face_boxes: list[tuple[int, int, int, int]],
) -> tuple[tuple[int, int, int, int], float] | None:
    """Detect a handheld mobile phone or glowing external screen inside the camera view."""
    _ensure_vision_libs()
    height, width = gray.shape[:2]
    frame_area = float(height * width)
    if frame_area <= 0:
        return None

    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    kernel = np.ones((5, 5), np.uint8)

    # Pass 1: Bright rectangular smartphone screen (with dark bezel or strong local luminance contrast).
    _, bright_mask = cv2.threshold(blurred, 178, 255, cv2.THRESH_BINARY)
    bright_mask = cv2.morphologyEx(bright_mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(bright_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < frame_area * 0.022 or area > frame_area * 0.45:
            continue
        bx, by, bw, bh = cv2.boundingRect(cnt)
        if bx <= 6 or by <= 6 or bx + bw >= width - 6 or by + bh >= height - 6:
            continue
        ar = bw / float(max(bh, 1))
        if not (0.38 <= ar <= 0.78 or 1.32 <= ar <= 2.35):
            continue
        extent = area / float(max(bw * bh, 1))
        if extent < 0.74:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.04 * peri, True)
        if not (4 <= len(approx) <= 7):
            continue
        if any(_iou((bx, by, bw, bh), fbox) > 0.55 for fbox in face_boxes):
            continue

        pad_x = max(2, bw // 8)
        pad_y = max(2, bh // 8)
        inner = gray[by + pad_y : by + bh - pad_y, bx + pad_x : bx + bw - pad_x]
        if inner.size == 0:
            continue
        inner_mean = float(np.mean(inner))

        margin = max(6, min(bw, bh) // 4)
        ox1 = max(0, bx - margin)
        oy1 = max(0, by - margin)
        ox2 = min(width, bx + bw + margin)
        oy2 = min(height, by + bh + margin)
        ring_mask = np.ones((oy2 - oy1, ox2 - ox1), dtype=np.uint8)
        ring_mask[by - oy1 : by + bh - oy1, bx - ox1 : bx + bw - ox1] = 0
        outer_pixels = gray[oy1:oy2, ox1:ox2][ring_mask == 1]
        if outer_pixels.size == 0:
            continue
        outer_mean = float(np.mean(outer_pixels))

        if inner_mean >= 175.0 and (inner_mean - outer_mean) >= 28.0:
            conf = min(0.97, 0.80 + (inner_mean - outer_mean) / 255.0)
            return (bx, by, bw, bh), conf

    # Pass 2: Dark handheld device held inside the frame (e.g., phone back/camera raised toward screen).
    edges = cv2.Canny(blurred, 55, 155)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    edge_contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in edge_contours:
        area = cv2.contourArea(cnt)
        if area < frame_area * 0.03 or area > frame_area * 0.36:
            continue
        bx, by, bw, bh = cv2.boundingRect(cnt)
        if bx <= 10 or by <= 10 or bx + bw >= width - 10 or by + bh >= height - 10:
            continue
        ar = bw / float(max(bh, 1))
        if not (0.40 <= ar <= 0.74):
            continue
        extent = area / float(max(bw * bh, 1))
        if extent < 0.78:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.035 * peri, True)
        if not (4 <= len(approx) <= 6):
            continue
        if any(_iou((bx, by, bw, bh), fbox) > 0.45 for fbox in face_boxes):
            continue

        inner = gray[by + 4 : by + bh - 4, bx + 4 : bx + bw - 4]
        if inner.size == 0:
            continue
        inner_mean = float(np.mean(inner))
        inner_std = float(np.std(inner))
        margin = max(6, bw // 4)
        ox1, oy1 = max(0, bx - margin), max(0, by - margin)
        ox2, oy2 = min(width, bx + bw + margin), min(height, by + bh + margin)
        ring_mask = np.ones((oy2 - oy1, ox2 - ox1), dtype=np.uint8)
        ring_mask[by - oy1 : by + bh - oy1, bx - ox1 : bx + bw - ox1] = 0
        outer_pixels = gray[oy1:oy2, ox1:ox2][ring_mask == 1]
        if outer_pixels.size == 0:
            continue
        outer_mean = float(np.mean(outer_pixels))
        if inner_mean < 68.0 and inner_std < 35.0 and (outer_mean - inner_mean) >= 32.0:
            return (bx, by, bw, bh), 0.87

    return None


def analyze_bgr_frame(
    frame: np.ndarray,
    tracker: _AttemptTracker | None = None,
    baseline_cx: float | None = None,
    baseline_cy: float | None = None,
) -> FrameAnalysis:
    """Analyze a single BGR webcam frame using OpenCV YuNet/Haar detectors and image telemetry."""
    _ensure_vision_libs()
    _DETECTORS.ensure_loaded()
    height, width = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    mean_luma = float(np.mean(gray))
    contrast = float(np.std(gray))
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    # Motion / frozen-feed check on a small Gaussian-smoothed thumbnail.
    thumb = cv2.resize(gray, (64, 48), interpolation=cv2.INTER_AREA)
    thumb = cv2.GaussianBlur(thumb, (5, 5), 0)
    motion_score = 10.0
    if tracker is not None:
        if tracker.prev_thumb is not None:
            motion_score = float(np.mean(cv2.absdiff(thumb, tracker.prev_thumb)))
        tracker.prev_thumb = thumb

    if mean_luma < 20.0 and contrast < 12.0:
        return FrameAnalysis(
            status="camera_obstructed",
            message="Camera lens appears covered or completely dark.",
            severity="high",
            confidence=0.95,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            event_type="camera_obstructed",
        )

    yunet_faces = _DETECTORS.detect_yunet(frame)
    if not yunet_faces and mean_luma < 120.0:
        # Retry once with CLAHE-normalized lighting when room is dim or backlit.
        yunet_faces = _DETECTORS.detect_yunet(_enhance_bgr_for_detection(frame))

    detected_face_boxes = [f["box"] for f in yunet_faces]
    yolo_phones = _DETECTORS.detect_mobile_phones_yolo(frame, conf_thresh=0.42)
    phone_hit = yolo_phones[0] if yolo_phones else _detect_mobile_device(gray, detected_face_boxes)
    if phone_hit is not None:
        (px, py, pw, ph), phone_conf = phone_hit
        norm_faces = [
            {
                "x": f["box"][0] / width,
                "y": f["box"][1] / height,
                "w": f["box"][2] / width,
                "h": f["box"][3] / height,
            }
            for f in yunet_faces
        ]
        return FrameAnalysis(
            status="mobile_phone",
            message="Mobile phone or external screen detected in camera view.",
            severity="critical",
            confidence=phone_conf,
            face_count=len(yunet_faces),
            faces=norm_faces,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            event_type="mobile_phone",
            annotated_boxes=[(px, py, pw, ph, "MOBILE DEVICE DETECTED")],
        )

    if yunet_faces:
        return _analyze_yunet_faces(
            yunet_faces,
            width=width,
            height=height,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            tracker=tracker,
            baseline_cx=baseline_cx,
            baseline_cy=baseline_cy,
        )

    # Fallback path when running with OpenCV Haar cascades without YuNet.
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    eq_gray = clahe.apply(gray)
    if _DETECTORS.frontal_face is not None:
        detected = _DETECTORS.frontal_face.detectMultiScale(
            eq_gray,
            scaleFactor=1.12,
            minNeighbors=5,
            minSize=(max(40, width // 12), max(40, height // 12)),
        )
        haar_boxes = _merge_overlapping_boxes(
            [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in detected]
        )
        if haar_boxes:
            synthetic = [
                {
                    "box": box,
                    "score": 0.85,
                    "right_eye": (box[0] + box[2] * 0.35, box[1] + box[3] * 0.38),
                    "left_eye": (box[0] + box[2] * 0.65, box[1] + box[3] * 0.38),
                    "nose": (box[0] + box[2] * 0.5, box[1] + box[3] * 0.54),
                    "mouth_right": (box[0] + box[2] * 0.38, box[1] + box[3] * 0.75),
                    "mouth_left": (box[0] + box[2] * 0.62, box[1] + box[3] * 0.75),
                }
                for box in haar_boxes
            ]
            return _analyze_yunet_faces(
                synthetic,
                width=width,
                height=height,
                mean_luma=mean_luma,
                contrast=contrast,
                sharpness=sharpness,
                motion_score=motion_score,
                tracker=tracker,
                baseline_cx=baseline_cx,
                baseline_cy=baseline_cy,
            )

    if _DETECTORS.profile_face is not None:
        for flipped_flag, direction_label in ((False, "left"), (True, "right")):
            sample = cv2.flip(eq_gray, 1) if flipped_flag else eq_gray
            profs = _DETECTORS.profile_face.detectMultiScale(
                sample,
                scaleFactor=1.12,
                minNeighbors=7,
                minSize=(max(56, width // 9), max(56, height // 9)),
            )
            if len(profs) > 0:
                px, py, pw, ph = [int(v) for v in profs[0]]
                x = max(0, width - px - pw) if flipped_flag else px
                return FrameAnalysis(
                    status="head_turned",
                    message=f"Head turned {direction_label} away from the screen.",
                    severity="medium",
                    confidence=0.84,
                    face_count=1,
                    faces=[{"x": x / width, "y": py / height, "w": pw / width, "h": ph / height}],
                    mean_luma=mean_luma,
                    contrast=contrast,
                    sharpness=sharpness,
                    motion_score=motion_score,
                    direction=direction_label,
                    event_type="head_turned",
                    annotated_boxes=[(x, py, pw, ph, f"TURNED {direction_label.upper()}")],
                )

    return FrameAnalysis(
        status="no_face",
        message="No face detected in the camera view.",
        severity="high",
        confidence=0.92,
        face_count=0,
        mean_luma=mean_luma,
        contrast=contrast,
        sharpness=sharpness,
        motion_score=motion_score,
        event_type="no_face",
    )


def _analyze_yunet_faces(
    detected_faces: list[dict[str, Any]],
    *,
    width: int,
    height: int,
    mean_luma: float,
    contrast: float,
    sharpness: float,
    motion_score: float,
    tracker: _AttemptTracker | None,
    baseline_cx: float | None,
    baseline_cy: float | None,
) -> FrameAnalysis:
    norm_faces = [
        {
            "x": f["box"][0] / width,
            "y": f["box"][1] / height,
            "w": f["box"][2] / width,
            "h": f["box"][3] / height,
        }
        for f in detected_faces
    ]

    if len(detected_faces) > 1:
        annotated = [
            (*f["box"], f"PERSON {idx + 1}")
            for idx, f in enumerate(detected_faces)
        ]
        max_conf = max(f["score"] for f in detected_faces)
        return FrameAnalysis(
            status="multiple_faces",
            message=f"{len(detected_faces)} faces detected in the camera view.",
            severity="high",
            confidence=min(0.99, max(0.85, max_conf)),
            face_count=len(detected_faces),
            eye_count=len(detected_faces) * 2,
            faces=norm_faces,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            event_type="multiple_faces",
            annotated_boxes=annotated,
        )

    face = detected_faces[0]
    fx, fy, fw, fh = face["box"]
    cx = (fx + fw * 0.5) / width
    cy = (fy + fh * 0.5) / height
    yaw_ratio, pitch_ratio = _estimate_pose_from_landmarks(face)

    if tracker is not None:
        if tracker.smooth_cx is None:
            tracker.smooth_cx = cx
            tracker.smooth_cy = cy
            tracker.smooth_yaw = yaw_ratio
            tracker.smooth_pitch = pitch_ratio
        else:
            tracker.smooth_cx = 0.55 * cx + 0.45 * tracker.smooth_cx
            tracker.smooth_cy = 0.55 * cy + 0.45 * tracker.smooth_cy
            tracker.smooth_yaw = 0.65 * yaw_ratio + 0.35 * (tracker.smooth_yaw if tracker.smooth_yaw is not None else yaw_ratio)
            tracker.smooth_pitch = 0.65 * pitch_ratio + 0.35 * (tracker.smooth_pitch if tracker.smooth_pitch is not None else pitch_ratio)
        eval_cx = tracker.smooth_cx
        eval_cy = tracker.smooth_cy
        eval_yaw = tracker.smooth_yaw
        eval_pitch = tracker.smooth_pitch
    else:
        eval_cx, eval_cy, eval_yaw, eval_pitch = cx, cy, yaw_ratio, pitch_ratio

    landmarks = [
        (int(round(face["right_eye"][0])), int(round(face["right_eye"][1]))),
        (int(round(face["left_eye"][0])), int(round(face["left_eye"][1]))),
        (int(round(face["nose"][0])), int(round(face["nose"][1]))),
        (int(round(face["mouth_right"][0])), int(round(face["mouth_right"][1]))),
        (int(round(face["mouth_left"][0])), int(round(face["mouth_left"][1]))),
    ]

    if tracker is not None and motion_score < 0.22:
        return FrameAnalysis(
            status="static_frame",
            message="Camera feed appears frozen.",
            severity="high",
            confidence=0.84,
            face_count=1,
            eye_count=2,
            faces=norm_faces,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            yaw_ratio=eval_yaw,
            pitch_ratio=eval_pitch,
            event_type="static_frame",
            annotated_boxes=[(fx, fy, fw, fh, "STATIC FEED")],
            landmarks=landmarks,
        )

    # Allow free eye movement and natural reading lean; only flag clear sustained full-head turns.
    rel_yaw = eval_yaw - (tracker.baseline_yaw if (tracker and tracker.baseline_yaw is not None) else 0.0)
    cx_shift = abs(eval_cx - baseline_cx) if baseline_cx is not None else 0.0
    turn_direction = None
    if rel_yaw < -0.56:
        turn_direction = "left"
    elif rel_yaw > 0.56:
        turn_direction = "right"
    elif eval_cx < 0.08 or (cx_shift > 0.36 and eval_cx < (baseline_cx or 0.5) and rel_yaw < -0.32):
        turn_direction = "left"
    elif eval_cx > 0.92 or (cx_shift > 0.36 and eval_cx > (baseline_cx or 0.5) and rel_yaw > 0.32):
        turn_direction = "right"

    if turn_direction is not None:
        return FrameAnalysis(
            status="head_turned",
            message=f"Head turned sharply {turn_direction} — please face the screen.",
            severity="medium",
            confidence=0.89,
            face_count=1,
            eye_count=2,
            faces=norm_faces,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            yaw_ratio=eval_yaw,
            pitch_ratio=eval_pitch,
            direction=turn_direction,
            event_type="head_turned",
            annotated_boxes=[(fx, fy, fw, fh, f"HEAD TURNED ({turn_direction.upper()})")],
            landmarks=landmarks,
        )

    rel_pitch = eval_pitch - (tracker.baseline_pitch if (tracker and tracker.baseline_pitch is not None) else 0.5)
    head_down = eval_pitch > 0.93 or eval_cy > 0.90 or (
        tracker is not None and tracker.baseline_pitch is not None and rel_pitch > 0.44 and eval_pitch > 0.88
    )

    if head_down:
        return FrameAnalysis(
            status="looking_away",
            message="Head tilted sharply downward — keep your head facing the screen.",
            severity="medium",
            confidence=0.86,
            face_count=1,
            eye_count=2,
            faces=norm_faces,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            yaw_ratio=eval_yaw,
            pitch_ratio=eval_pitch,
            direction="down",
            event_type="looking_away",
            annotated_boxes=[(fx, fy, fw, fh, "HEAD TILTED DOWN")],
            landmarks=landmarks,
        )

    if mean_luma < 24.0:
        return FrameAnalysis(
            status="low_light",
            message="Low ambient lighting detected.",
            severity="low",
            confidence=0.86,
            face_count=1,
            eye_count=2,
            faces=norm_faces,
            mean_luma=mean_luma,
            contrast=contrast,
            sharpness=sharpness,
            motion_score=motion_score,
            yaw_ratio=eval_yaw,
            pitch_ratio=eval_pitch,
            event_type="low_light",
            annotated_boxes=[(fx, fy, fw, fh, "LOW LIGHT")],
            landmarks=landmarks,
        )

    return FrameAnalysis(
        status="clear",
        message="Monitoring active — eye movement is normal; keep your head facing the screen.",
        severity="info",
        confidence=min(0.99, max(0.88, face["score"])),
        face_count=1,
        eye_count=2,
        faces=norm_faces,
        mean_luma=mean_luma,
        contrast=contrast,
        sharpness=sharpness,
        motion_score=motion_score,
        yaw_ratio=eval_yaw,
        pitch_ratio=eval_pitch,
        annotated_boxes=[(fx, fy, fw, fh, "VERIFIED")],
        landmarks=landmarks,
    )


def render_evidence_snapshot(
    frame: np.ndarray,
    analysis: FrameAnalysis,
    trust_score: int,
    attempt_id: int,
) -> str | None:
    """Annotate an evidence frame with OpenCV overlays and persist as JPEG."""
    _ensure_vision_libs()
    folder = Path(current_app.config["PROCTOR_EVIDENCE_FOLDER"]) / f"attempt_{attempt_id}"
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    target = folder / filename

    canvas = frame.copy()
    h, w = canvas.shape[:2]

    color = (46, 84, 224) if analysis.severity in ("high", "critical") else (32, 148, 224)
    for (x, y, bw, bh, tag) in analysis.annotated_boxes:
        cv2.rectangle(canvas, (x, y), (x + bw, y + bh), color, 2)
        cv2.putText(
            canvas,
            tag,
            (x, max(20, y - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            color,
            1,
            cv2.LINE_AA,
        )
    for lx, ly in analysis.landmarks:
        cv2.circle(canvas, (lx, ly), 2, (166, 239, 216), -1, cv2.LINE_AA)

    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, 0), (w, 32), (23, 32, 51), -1)
    cv2.addWeighted(overlay, 0.78, canvas, 0.22, 0, canvas)
    label = (analysis.event_type or analysis.status).replace("_", " ").upper()
    stamp = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    cv2.putText(
        canvas,
        f"CAMERASECURE | {label} | TRUST {trust_score}% | {stamp}",
        (10, 21),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.44,
        (240, 245, 255),
        1,
        cv2.LINE_AA,
    )

    ok, encoded = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if not ok:
        return None
    target.write_bytes(encoded.tobytes())
    return f"attempt_{attempt_id}/{filename}"


def ensure_proctor_tables() -> None:
    """Create CameraSecure database tables if they do not exist yet."""
    for model in (QuizProctorPolicy, ProctorSession, ProctorEvent):
        model.__table__.create(bind=db.engine, checkfirst=True)


def get_quiz_policy(quiz: Quiz) -> dict[str, Any]:
    """Return effective CameraSecure policy for a quiz, defaulting cleanly when unset."""
    try:
        policy = quiz.proctor_policy
    except Exception:
        db.session.rollback()
        ensure_proctor_tables()
        policy = quiz.proctor_policy
    default_enabled = bool(current_app.config.get("PROCTOR_ENABLED", True))
    default_strict = bool(current_app.config.get("PROCTOR_DEFAULT_STRICT_MODE", True))
    default_interval = int(current_app.config.get("PROCTOR_SAMPLE_INTERVAL_MS", 1800))
    default_max = int(current_app.config.get("PROCTOR_DEFAULT_MAX_VIOLATIONS", 3))
    if policy is None:
        return {
            "proctoring_enabled": default_enabled,
            "strict_mode": default_strict,
            "max_violations": default_max,
            "sample_interval_ms": default_interval,
        }
    return {
        "proctoring_enabled": bool(policy.proctoring_enabled and default_enabled),
        "strict_mode": bool(policy.strict_mode),
        "max_violations": max(1, int(policy.max_violations or default_max)),
        "sample_interval_ms": max(1200, int(policy.sample_interval_ms or default_interval)),
    }


def save_quiz_policy(
    quiz: Quiz,
    *,
    proctoring_enabled: bool,
    strict_mode: bool,
    max_violations: int,
) -> QuizProctorPolicy:
    """Create or update CameraSecure policy for a quiz."""
    policy = quiz.proctor_policy
    if policy is None:
        policy = QuizProctorPolicy(quiz_id=quiz.id)
        db.session.add(policy)
    policy.proctoring_enabled = bool(proctoring_enabled)
    policy.strict_mode = bool(strict_mode)
    policy.max_violations = max(2, min(25, int(max_violations)))
    policy.sample_interval_ms = int(current_app.config.get("PROCTOR_SAMPLE_INTERVAL_MS", 1800))
    return policy


def get_or_create_session(attempt: Attempt) -> ProctorSession:
    """Fetch or initialize the ProctorSession linked to an Attempt."""
    try:
        session = attempt.proctor_session
    except Exception:
        db.session.rollback()
        ensure_proctor_tables()
        session = attempt.proctor_session
    if session is None:
        session = ProctorSession(attempt_id=attempt.id)
        db.session.add(session)
        db.session.flush()
    return session


def compute_risk_level(trust_score: int) -> str:
    if trust_score >= 85:
        return "low"
    if trust_score >= 65:
        return "moderate"
    if trust_score >= 40:
        return "high"
    return "critical"


def _apply_violation_to_session(
    session: ProctorSession,
    event_type: str,
    severity: str,
    confidence: float,
    details: str,
    metrics: dict[str, Any] | None = None,
    snapshot_filename: str | None = None,
) -> ProctorEvent:
    penalty = SEVERITY_PENALTIES.get(event_type, 5)
    session.trust_score = max(0, session.trust_score - penalty)
    session.risk_level = compute_risk_level(session.trust_score)
    if event_type != "low_light":
        session.total_violations += 1

    if event_type == "no_face":
        session.no_face_count += 1
    elif event_type == "multiple_faces":
        session.multi_face_count += 1
    elif event_type in ("looking_away", "head_turned"):
        session.looking_away_count += 1
    elif event_type in ("tab_switch", "window_blur"):
        session.tab_switch_count += 1
    elif event_type == "fullscreen_exit":
        session.fullscreen_exit_count += 1
    elif event_type == "low_light":
        session.low_light_count += 1
    elif event_type in ("camera_obstructed", "static_frame", "mobile_phone"):
        session.spoof_or_obstructed_count += 1

    event = ProctorEvent(
        session_id=session.id,
        event_type=event_type,
        severity=severity,
        confidence=round(float(confidence), 3),
        details=details[:500],
        metrics_json=json.dumps(metrics) if metrics else None,
        snapshot_filename=snapshot_filename,
    )
    db.session.add(event)
    return event


def verify_calibration_frame(attempt: Attempt, frame_data: str) -> dict[str, Any]:
    """Validate pre-exam webcam setup and record baseline posture/lighting."""
    session = get_or_create_session(attempt)
    frame = decode_base64_frame(frame_data)
    analysis = analyze_bgr_frame(frame)

    if analysis.status == "clear" and analysis.faces:
        face = analysis.faces[0]
        tracker = _get_tracker(attempt.id)
        tracker.baseline_yaw = max(-0.22, min(0.22, analysis.yaw_ratio))
        tracker.baseline_pitch = max(0.35, min(0.75, analysis.pitch_ratio))
        session.camera_consent = True
        session.camera_ready = True
        session.baseline_center_x = round(face["x"] + face["w"] * 0.5, 4)
        session.baseline_center_y = round(face["y"] + face["h"] * 0.5, 4)
        session.baseline_face_area = round(face["w"] * face["h"], 4)
        session.baseline_brightness = round(analysis.mean_luma, 1)
        session.last_status = "ready"
        session.last_message = "Baseline calibrated. CameraSecure is ready."
        already_started = any(ev.event_type == "session_started" for ev in session.events)
        if not already_started:
            db.session.add(
                ProctorEvent(
                    session_id=session.id,
                    event_type="session_started",
                    severity="info",
                    confidence=analysis.confidence,
                    details="Webcam calibration passed with single centered face.",
                    metrics_json=json.dumps(analysis.to_metrics()),
                )
            )
        db.session.commit()
        return {
            "ready": True,
            "status": "ready",
            "message": "CameraSecure calibrated — single face verified.",
            "faces": analysis.faces,
            "trust_score": session.trust_score,
            "metrics": analysis.to_metrics(),
        }

    session.last_status = analysis.status
    session.last_message = analysis.message
    db.session.commit()
    return {
        "ready": False,
        "status": analysis.status,
        "message": analysis.message,
        "faces": analysis.faces,
        "trust_score": session.trust_score,
        "metrics": analysis.to_metrics(),
    }


def process_frame_submission(attempt: Attempt, frame_data: str) -> dict[str, Any]:
    """Run smoothed OpenCV cheat detection on an active exam frame and update state."""
    session = get_or_create_session(attempt)
    policy = get_quiz_policy(attempt.quiz)
    tracker = _get_tracker(attempt.id)

    frame = decode_base64_frame(frame_data)
    analysis = analyze_bgr_frame(
        frame,
        tracker=tracker,
        baseline_cx=session.baseline_center_x,
        baseline_cy=session.baseline_center_y,
    )

    session.camera_consent = True
    session.camera_ready = True
    session.frames_analyzed += 1
    session.last_frame_at = datetime.now(timezone.utc)
    if analysis.face_count == 1:
        session.face_present_frames += 1

    active_issue = analysis.event_type
    for key in list(tracker.streaks.keys()):
        if key != active_issue:
            tracker.streaks[key] = 0

    violation_logged = False
    confirmed_event: ProctorEvent | None = None
    ui_status = analysis.status
    ui_message = analysis.message

    if active_issue:
        tracker.streaks[active_issue] = tracker.streaks.get(active_issue, 0) + 1
        needed = SMOOTH_STREAK_THRESHOLDS.get(active_issue, 2)
        if active_issue == "mobile_phone" and analysis.confidence >= 0.55:
            needed = 1
        now = time.monotonic()
        cooldown = EVENT_COOLDOWN_SECONDS.get(active_issue, 10.0)
        last_logged = tracker.last_logged_at.get(active_issue, 0.0)

        if tracker.streaks[active_issue] >= needed:
            if now - last_logged >= cooldown:
                tracker.last_logged_at[active_issue] = now
                preview_trust = max(0, session.trust_score - SEVERITY_PENALTIES.get(active_issue, 5))
                snapshot_rel = render_evidence_snapshot(frame, analysis, preview_trust, attempt.id)
                confirmed_event = _apply_violation_to_session(
                    session,
                    event_type=active_issue,
                    severity=analysis.severity,
                    confidence=analysis.confidence,
                    details=analysis.message,
                    metrics=analysis.to_metrics(),
                    snapshot_filename=snapshot_rel,
                )
                violation_logged = True
        else:
            # Keep single-frame minor posture/head shifts calm in the HUD before gently nudging.
            if tracker.streaks[active_issue] == 1 and active_issue in (
                "head_turned",
                "looking_away",
                "no_face",
                "low_light",
                "static_frame",
            ):
                ui_status = "clear"
                ui_message = "Monitoring active — eye movement is normal; keep your head facing the screen."
            else:
                ui_status = "rechecking"
                ui_message = SMOOTH_PENDING_MESSAGES.get(active_issue, analysis.message)
    else:
        session.last_status = "clear"
        session.last_message = analysis.message

    if confirmed_event is not None:
        session.last_status = active_issue or analysis.status
        session.last_message = analysis.message
    elif ui_status == "rechecking":
        session.last_status = "rechecking"
        session.last_message = ui_message

    db.session.commit()

    mobile_detected = confirmed_event is not None and confirmed_event.event_type == "mobile_phone"
    should_auto_submit = bool(
        policy["strict_mode"] and (session.total_violations >= policy["max_violations"] or mobile_detected)
    )
    auto_submit_reason = (
        "Mobile phone or external screen scanning detected by CameraSecure."
        if mobile_detected
        else (analysis.message if should_auto_submit else None)
    )
    remaining_warnings = max(0, policy["max_violations"] - session.total_violations)
    return {
        "status": ui_status,
        "message": ui_message,
        "severity": "warning" if ui_status == "rechecking" else analysis.severity,
        "violation_logged": violation_logged,
        "event_type": confirmed_event.event_type if confirmed_event else None,
        "faces": analysis.faces,
        "face_count": analysis.face_count,
        "eye_count": analysis.eye_count,
        "trust_score": session.trust_score,
        "risk_level": session.risk_level,
        "total_violations": session.total_violations,
        "warning_number": session.total_violations,
        "remaining_warnings": remaining_warnings,
        "max_violations": policy["max_violations"],
        "strict_mode": policy["strict_mode"],
        "should_auto_submit": should_auto_submit,
        "auto_submit_reason": auto_submit_reason,
        "frames_analyzed": session.frames_analyzed,
        "metrics": analysis.to_metrics(),
    }


def record_browser_event(
    attempt: Attempt,
    event_type: str,
    details: str | None = None,
) -> dict[str, Any]:
    """Record browser integrity events (tab switch, blur, fullscreen exit, clipboard, camera denied)."""
    allowed_events = {
        "tab_switch": ("high", "Learner switched away from the assessment tab."),
        "window_blur": ("medium", "Assessment window lost active focus."),
        "fullscreen_exit": ("medium", "Learner exited fullscreen assessment mode."),
        "copy_paste": ("medium", "Restricted clipboard or developer shortcut blocked."),
        "camera_denied": ("high", "Camera permission denied or webcam unavailable during assessment."),
    }
    if event_type not in allowed_events:
        raise ValueError("Unsupported browser proctoring event type.")

    session = get_or_create_session(attempt)
    policy = get_quiz_policy(attempt.quiz)
    tracker = _get_tracker(attempt.id)

    now = time.monotonic()
    cooldown = EVENT_COOLDOWN_SECONDS.get(event_type, 5.0)
    last_logged = tracker.last_logged_at.get(event_type, 0.0)
    default_severity, default_detail = allowed_events[event_type]

    violation_logged = False
    if now - last_logged >= cooldown:
        tracker.last_logged_at[event_type] = now
        if event_type == "camera_denied":
            session.camera_ready = False
        _apply_violation_to_session(
            session,
            event_type=event_type,
            severity=default_severity,
            confidence=0.98,
            details=(details or default_detail).strip()[:500],
        )
        session.last_status = event_type
        session.last_message = (details or default_detail).strip()[:255]
        db.session.commit()
        violation_logged = True

    immediate_exit_violation = event_type in ("tab_switch", "fullscreen_exit")
    should_auto_submit = bool(
        immediate_exit_violation
        or (policy["strict_mode"] and session.total_violations >= policy["max_violations"])
    )
    auto_submit_reason = (
        "Assessment auto-submitted: switched browser tab."
        if event_type == "tab_switch"
        else (
            "Assessment auto-submitted: exited fullscreen mode."
            if event_type == "fullscreen_exit"
            else (default_detail if should_auto_submit else None)
        )
    )
    remaining_warnings = 0 if immediate_exit_violation else max(0, policy["max_violations"] - session.total_violations)
    return {
        "logged": violation_logged,
        "event_type": event_type,
        "trust_score": session.trust_score,
        "risk_level": session.risk_level,
        "total_violations": session.total_violations,
        "warning_number": session.total_violations,
        "remaining_warnings": remaining_warnings,
        "max_violations": policy["max_violations"],
        "strict_mode": policy["strict_mode"],
        "should_auto_submit": should_auto_submit,
        "auto_submit_reason": auto_submit_reason,
    }


def finalize_proctor_session(attempt: Attempt, reason: str = "submitted") -> None:
    """Mark a proctoring session finalized upon attempt submission and clean tracker."""
    session = attempt.proctor_session
    if session is not None:
        is_auto = reason == "strict_auto_submit"
        session.last_status = "auto_submitted" if is_auto else "completed"
        session.last_message = (
            "Assessment automatically submitted after integrity warning limit."
            if is_auto
            else "Assessment submitted."
        )
        db.session.add(
            ProctorEvent(
                session_id=session.id,
                event_type="session_submitted",
                severity="high" if is_auto else "info",
                confidence=1.0,
                details=(
                    f"Assessment auto-submitted by CameraSecure ({reason}) after {session.total_violations} warnings. Final trust score: {session.trust_score}%."
                    if is_auto
                    else f"Assessment finalized ({reason}). Final trust score: {session.trust_score}%."
                ),
            )
        )
    clear_attempt_tracker(attempt.id)


def format_attempt_duration(attempt: Attempt) -> str:
    """Format elapsed time between attempt start and submission."""
    if not attempt.started_at or not attempt.submitted_at:
        return "—"
    start = attempt.started_at.replace(tzinfo=timezone.utc) if attempt.started_at.tzinfo is None else attempt.started_at
    end = attempt.submitted_at.replace(tzinfo=timezone.utc) if attempt.submitted_at.tzinfo is None else attempt.submitted_at
    total_sec = max(0, int((end - start).total_seconds()))
    mins, secs = divmod(total_sec, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}h {mins}m {secs}s"
    if mins:
        return f"{mins}m {secs}s"
    return f"{secs}s"


def build_report_summary(attempt: Attempt) -> dict[str, Any]:
    """Summarize CameraSecure telemetry for reports, result badges, and audit detail pages."""
    session = attempt.proctor_session
    duration_text = format_attempt_duration(attempt)
    if session is None:
        return {
            "has_session": False,
            "trust_score": 100,
            "risk_level": "unmonitored",
            "risk_label": "Not monitored",
            "auto_submitted": False,
            "submission_mode": "Submitted manually",
            "duration_text": duration_text,
            "frames_analyzed": 0,
            "face_presence_pct": 0,
            "total_violations": 0,
            "camera_ready": False,
            "counts": {},
            "events": [],
        }
    presence_pct = (
        round((session.face_present_frames / session.frames_analyzed) * 100)
        if session.frames_analyzed > 0
        else 0
    )
    risk_labels = {
        "low": "Verified · Low risk",
        "moderate": "Moderate · Review",
        "high": "High risk · Flagged",
        "critical": "Critical · Integrity alert",
    }
    parsed_events = []
    for ev in session.events:
        metrics = {}
        if ev.metrics_json:
            try:
                metrics = json.loads(ev.metrics_json)
            except ValueError:
                metrics = {}
        parsed_events.append(
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "label": EVENT_LABELS.get(ev.event_type, ev.event_type.replace("_", " ").title()),
                "severity": ev.severity,
                "confidence": round(ev.confidence * 100),
                "details": ev.details,
                "metrics": metrics,
                "snapshot_filename": ev.snapshot_filename,
                "created_at": ev.created_at,
            }
        )
    is_auto_submitted = session.last_status == "auto_submitted" or any(
        ev["event_type"] == "session_submitted" and "strict_auto_submit" in ev["details"]
        for ev in parsed_events
    )
    is_timer_expired = any(
        ev["event_type"] == "session_submitted" and "timer_expired" in ev["details"]
        for ev in parsed_events
    )
    submission_mode = (
        "Auto-submitted (warning limit)"
        if is_auto_submitted
        else ("Auto-submitted (time expired)" if is_timer_expired else "Submitted manually")
    )
    return {
        "has_session": True,
        "session": session,
        "trust_score": session.trust_score,
        "risk_level": session.risk_level,
        "risk_label": risk_labels.get(session.risk_level, session.risk_level.title()),
        "auto_submitted": is_auto_submitted,
        "submission_mode": submission_mode,
        "duration_text": duration_text,
        "frames_analyzed": session.frames_analyzed,
        "face_presence_pct": presence_pct,
        "total_violations": session.total_violations,
        "camera_ready": session.camera_ready,
        "counts": {
            "no_face": session.no_face_count,
            "multiple_faces": session.multi_face_count,
            "looking_away": session.looking_away_count,
            "tab_switch": session.tab_switch_count,
            "fullscreen_exit": session.fullscreen_exit_count,
            "low_light": session.low_light_count,
            "spoof_or_obstructed": session.spoof_or_obstructed_count,
            "mobile_phone": sum(1 for ev in session.events if ev.event_type == "mobile_phone"),
        },
        "events": parsed_events,
    }
