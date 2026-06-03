from __future__ import annotations

import json
import queue
import socket
import threading
from urllib.parse import urlparse

from core.messages import ControlCommand, TuningConfig


class RobotClientNode:
    """Send PWM commands to JetBot with non-blocking UDP or HTTP fallback."""

    def __init__(self, robot_url: str):
        self.robot_url = robot_url.rstrip("/")
        self.robot_transport = "udp"
        self.robot_udp_port = 5001
        self._config_lock = threading.Lock()
        self._udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._send_queue: queue.Queue[dict] = queue.Queue(maxsize=1)
        self._worker = threading.Thread(target=self._send_loop, daemon=True)
        self._worker.start()

    def update_config(self, config: TuningConfig) -> None:
        with self._config_lock:
            self.robot_url = config.robot_url.rstrip("/")
            self.robot_transport = str(config.robot_transport).strip().lower()
            self.robot_udp_port = int(config.robot_udp_port)

    def update_url(self, robot_url: str) -> None:
        with self._config_lock:
            self.robot_url = robot_url.rstrip("/")

    def send(self, command: ControlCommand, config: TuningConfig) -> None:
        if not command.send_pwm or not config.send_pwm:
            return
        self._enqueue_latest({"left": command.left_pwm, "right": command.right_pwm})

    def stop(self) -> None:
        self._enqueue_latest({"left": 0.0, "right": 0.0})

    def _enqueue_latest(self, payload: dict) -> None:
        try:
            self._send_queue.put_nowait(payload)
        except queue.Full:
            try:
                self._send_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._send_queue.put_nowait(payload)
            except queue.Full:
                pass

    def _send_loop(self) -> None:
        while True:
            payload = self._send_queue.get()
            try:
                if self._use_udp():
                    self._send_udp(payload)
                else:
                    self._post_json_fire_and_forget("/motor", payload)
            except OSError:
                pass

    def _use_udp(self) -> bool:
        with self._config_lock:
            return self.robot_transport == "udp"

    def _send_udp(self, payload: dict) -> None:
        with self._config_lock:
            robot_url = self.robot_url
            udp_port = self.robot_udp_port

        host = self._robot_host(robot_url)
        if not host:
            return

        message = f"{float(payload['left']):.4f},{float(payload['right']):.4f}".encode("utf-8")
        self._udp_socket.sendto(message, (host, udp_port))

    def _post_json_fire_and_forget(self, path: str, payload: dict) -> None:
        with self._config_lock:
            robot_url = self.robot_url

        host = self._robot_host(robot_url)
        if not host:
            return

        parsed = urlparse(robot_url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        base_path = parsed.path.rstrip("/")
        request_path = f"{base_path}{path}" if base_path else path
        data = json.dumps(payload).encode("utf-8")
        request = (
            f"POST {request_path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(data)}\r\n"
            "Connection: close\r\n"
            "\r\n"
        ).encode("ascii") + data

        with socket.create_connection((host, port), timeout=0.02) as sock:
            sock.sendall(request)

    def _robot_host(self, robot_url: str) -> str | None:
        parsed = urlparse(robot_url)
        if parsed.hostname:
            return parsed.hostname
        return robot_url.split(":")[0].strip() or None

