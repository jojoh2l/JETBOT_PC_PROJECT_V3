from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TuningConfig:
    camera_url: str = "http://172.20.10.2:5000/video_feed"
    video_loop: bool = True
    robot_url: str = "http://172.20.10.2:5000"
    robot_transport: str = "udp"
    robot_udp_port: int = 5001
    dashboard_host: str = "0.0.0.0"
    dashboard_port: int = 7000
    loop_hz: float = 12.0
    dashboard_fps: float = 6
    dashboard_jpeg_quality: int = 70
    dashboard_scale: float = 0.75

    mode: str = "idle"
    send_pwm: bool = False

    enable_road: bool = True
    enable_collision: bool = True
    enable_yolo: bool = False
    road_every: int = 1
    collision_every: int = 3
    yolo_every: int = 8

    road_model_path: str = "models/best_steering_model_xy.pth"
    collision_model_path: str = "models/best_model (2).pth"
    yolo_model_path: str = "models/best_for_train_traffice_sign.pt"
    yolo_confidence: float = 0.5
    mission_crosswalk_arm_y: float = 0.45
    mission_crosswalk_trigger_y: float = 0.62
    mission_stop_trigger_y: float = 0.58
    mission_stop_area_ratio: float = 0.08
    mission_stop_seconds: float = 3.0
    mission_turn_seconds: float = 0.45
    mission_sign_cooldown: float = 2.0

    base_pwm: float = 0.18
    max_pwm: float = 0.35
    road_target_x: float = 0.5
    road_deadzone: float = 0.03
    pid_kp: float = 0.45
    pid_ki: float = 0.0
    pid_kd: float = 0.05

    collision_stop_threshold: float = 0.70
    collision_slow_threshold: float = 0.45
    slow_pwm_scale: float = 0.55
    recovery_reverse_turn_seconds: float = 0.35
    recovery_reverse_seconds: float = 0.25

    manual_left_pwm: float = 0.0
    manual_right_pwm: float = 0.0

    log_enabled: bool = True
    log_dir: str = "logs"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FramePacket:
    frame_id: int
    timestamp: float
    frame: Any


@dataclass
class AIOutput:
    frame_id: int
    timestamp: float
    road_x: float | None = None
    road_y: float | None = None
    collision_probs: dict[str, float] = field(default_factory=dict)
    collision_class: str | None = None
    collision_score: float | None = None
    yolo_count: int = 0
    yolo_labels: list[str] = field(default_factory=list)
    yolo_detections: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ControlCommand:
    left_pwm: float = 0.0
    right_pwm: float = 0.0
    decision: str = "idle"
    reason: str = ""
    send_pwm: bool = False
    debug: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RuntimeStatus:
    running: bool = False
    frame_id: int = 0
    fps: float = 0.0
    frame_age_ms: float = 0.0
    last_error: str = ""
    ai: dict[str, Any] = field(default_factory=dict)
    command: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
