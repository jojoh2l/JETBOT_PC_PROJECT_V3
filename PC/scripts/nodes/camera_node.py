from __future__ import annotations

import threading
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
        self.latest_packet: FramePacket | None = None
        self.latest_read_id = 0
        self.last_error = ""
        self.running = False
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.video_period = 0.0
        self.last_video_read_time = 0.0

    def update_source(self, stream_url: str, loop_video: bool = True) -> None:
        if str(stream_url) == str(self.stream_url) and bool(loop_video) == self.loop_video:
            return
        self.stop()
        self.stream_url = stream_url
        self.loop_video = loop_video

    def start(self) -> None:
        if self._is_video_file():
            if self.cap is None:
                self._open_capture()
            return

        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._capture_loop, daemon=True)
        self.thread.start()

    def _open_capture(self) -> None:
        source = self._opencv_source()
        self.cap = cv2.VideoCapture(source)
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open camera stream: {self.stream_url}")
        self._configure_capture()

    def read(self) -> FramePacket | None:
        if self._is_video_file():
            if self.cap is None:
                self.start()
            return self._read_video_frame()

        if not self.running:
            self.start()

        with self.lock:
            if self.last_error:
                error = self.last_error
                self.last_error = ""
                raise RuntimeError(error)
            packet = self.latest_packet
            if packet is None or packet.frame_id == self.latest_read_id:
                return None
            self.latest_read_id = packet.frame_id
            return packet

    def stop(self) -> None:
        self.running = False
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=0.5)
        self.thread = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        with self.lock:
            self.latest_packet = None
            self.latest_read_id = 0
            self.last_error = ""
        self.video_period = 0.0
        self.last_video_read_time = 0.0

    def latest(self) -> FramePacket | None:
        with self.lock:
            return self.latest_packet

    def _capture_loop(self) -> None:
        while self.running:
            if self.cap is None:
                try:
                    self._open_capture()
                except RuntimeError as exc:
                    with self.lock:
                        self.last_error = str(exc)
                    time.sleep(0.5)
                    continue

            ok, frame = self.cap.read()
            if not ok and self.loop_video and self._is_video_file():
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self.cap.read()

            if not ok:
                time.sleep(0.005)
                continue

            self.frame_id += 1
            packet = FramePacket(frame_id=self.frame_id, timestamp=time.time(), frame=frame)
            with self.lock:
                self.latest_packet = packet

    def _read_video_frame(self) -> FramePacket | None:
        assert self.cap is not None
        if self.video_period > 0.0 and self.last_video_read_time > 0.0:
            elapsed = time.time() - self.last_video_read_time
            if elapsed < self.video_period:
                time.sleep(self.video_period - elapsed)

        ok, frame = self.cap.read()
        if not ok and self.loop_video:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()

        if not ok:
            return None

        self.last_video_read_time = time.time()
        self.frame_id += 1
        return FramePacket(frame_id=self.frame_id, timestamp=self.last_video_read_time, frame=frame)

    def _configure_capture(self) -> None:
        assert self.cap is not None
        if self._is_video_file():
            fps = self.cap.get(cv2.CAP_PROP_FPS)
            self.video_period = 1.0 / fps if fps and fps > 1.0 else 0.0
            self.last_video_read_time = 0.0
            return

        try:
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass

    def _opencv_source(self):
        source = str(self.stream_url).strip()
        if source.isdigit():
            return int(source)
        return source

    def _is_video_file(self) -> bool:
        source = str(self.stream_url).lower()
        return any(source.endswith(suffix) for suffix in self.VIDEO_SUFFIXES)
