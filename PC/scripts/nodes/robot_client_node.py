from __future__ import annotations

import json
import urllib.error
import urllib.request

from core.messages import ControlCommand, TuningConfig


class RobotClientNode:
    """Send PWM commands to JetBot Flask endpoint."""

    def __init__(self, robot_url: str):
        self.robot_url = robot_url.rstrip("/")

    def update_url(self, robot_url: str) -> None:
        self.robot_url = robot_url.rstrip("/")

    def send(self, command: ControlCommand, config: TuningConfig) -> None:
        if not command.send_pwm or not config.send_pwm:
            return
        self._post_json("/motor", {"left": command.left_pwm, "right": command.right_pwm})

    def stop(self) -> None:
        self._post_json("/motor", {"left": 0.0, "right": 0.0})

    def _post_json(self, path: str, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.robot_url}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=0.01).read()
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Robot request failed: {exc}") from exc

