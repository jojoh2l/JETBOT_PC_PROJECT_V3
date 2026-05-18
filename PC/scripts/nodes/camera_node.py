from __future__ import annotations

import time

import cv2

from core.messages import FramePacket


class CameraNode:
    """Receive frames from JetBot MJPEG stream or a local camera/video source."""

    VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".m4v"}

    def __init__(self, stream_url: str, loop_video: bool = True):
        self.stream_url = stream_url
        self.loop_video = loop_video
        self.cap: cv2.VideoCapture | None = None
        self.frame_id = 0

    def update_source(self, stream_url: str, loop_video: bool = True) -> None:
        if str(stream_url) == str(self.stream_url) and bool(loop_video) == self.loop_video:
            return
        self.stop()
        self.stream_url = stream_url
        self.loop_video = loop_video

    def start(self) -> None:
        source = self._opencv_source()
        self.cap = cv2.VideoCapture(source)
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open camera stream: {self.stream_url}")

    def read(self) -> FramePacket | None:
        if self.cap is None:
            self.start()

        assert self.cap is not None
        ok, frame = self.cap.read()
        if not ok and self.loop_video and self._is_video_file():
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()

        if not ok:
            return None

        self.frame_id += 1
        return FramePacket(frame_id=self.frame_id, timestamp=time.time(), frame=frame)

    def stop(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def _opencv_source(self):
        source = str(self.stream_url).strip()
        if source.isdigit():
            return int(source)
        return source

    def _is_video_file(self) -> bool:
        source = str(self.stream_url).lower()
        return any(source.endswith(suffix) for suffix in self.VIDEO_SUFFIXES)
