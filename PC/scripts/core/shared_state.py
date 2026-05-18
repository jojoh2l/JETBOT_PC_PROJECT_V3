from __future__ import annotations

import threading
from typing import Any

import cv2

from .messages import RuntimeStatus


class SharedState:
    """Thread-safe bridge between the runtime loop and dashboard."""

    def __init__(self):
        self._lock = threading.Lock()
        self._status = RuntimeStatus()
        self._latest_jpeg: bytes | None = None
        self._frames: dict[str, bytes] = {}

    def update_frame(self, frame: Any, jpeg_quality: int = 80, scale: float = 1.0) -> None:
        frame = self._prepare_frame(frame, scale)
        ok, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)])
        if not ok:
            return
        with self._lock:
            self._latest_jpeg = buffer.tobytes()
            self._frames["combined"] = buffer.tobytes()

    def update_frames(self, frames: dict[str, Any], jpeg_quality: int = 80, scale: float = 1.0) -> None:
        encoded_frames: dict[str, bytes] = {}
        for name, frame in frames.items():
            frame = self._prepare_frame(frame, scale)
            ok, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)])
            if ok:
                encoded_frames[name] = buffer.tobytes()

        with self._lock:
            self._frames.update(encoded_frames)
            if "combined" in encoded_frames:
                self._latest_jpeg = encoded_frames["combined"]
            elif "raw" in encoded_frames:
                self._latest_jpeg = encoded_frames["raw"]

    def update_status(self, **values: Any) -> None:
        with self._lock:
            for key, value in values.items():
                if hasattr(self._status, key):
                    setattr(self._status, key, value)

    def status_dict(self) -> dict[str, Any]:
        with self._lock:
            return self._status.to_dict()

    def latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._latest_jpeg

    def latest_jpeg_for(self, name: str) -> bytes | None:
        with self._lock:
            return self._frames.get(name) or self._latest_jpeg

    def _prepare_frame(self, frame: Any, scale: float) -> Any:
        if scale >= 0.99:
            return frame
        height, width = frame.shape[:2]
        new_width = max(1, int(width * scale))
        new_height = max(1, int(height * scale))
        return cv2.resize(frame, (new_width, new_height), interpolation=cv2.INTER_AREA)
