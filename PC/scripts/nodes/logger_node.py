from __future__ import annotations

import csv
import json
import time
from pathlib import Path

from core.messages import AIOutput, ControlCommand, TuningConfig


class CsvLoggerNode:
    """Append one row per control-loop tick."""

    def __init__(self, log_dir: str | Path):
        self.log_dir = Path(log_dir).resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        session = time.strftime("%Y%m%d_%H%M%S")
        self.path = self.log_dir / f"run_{session}.csv"
        self._file = self.path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(
            self._file,
            fieldnames=[
                "timestamp",
                "frame_id",
                "mode",
                "road_x",
                "road_y",
                "collision_class",
                "collision_score",
                "yolo_count",
                "left_pwm",
                "right_pwm",
                "decision",
                "reason",
                "ai_latency_ms",
                "collision_probs_json",
                "yolo_labels_json",
                "yolo_detections_json",
                "command_debug_json",
            ],
        )
        self._writer.writeheader()

    def write(self, ai: AIOutput, command: ControlCommand, config: TuningConfig) -> None:
        if not config.log_enabled:
            return
        self._writer.writerow(
            {
                "timestamp": f"{ai.timestamp:.3f}",
                "frame_id": ai.frame_id,
                "mode": config.mode,
                "road_x": ai.road_x,
                "road_y": ai.road_y,
                "collision_class": ai.collision_class,
                "collision_score": ai.collision_score,
                "yolo_count": ai.yolo_count,
                "left_pwm": command.left_pwm,
                "right_pwm": command.right_pwm,
                "decision": command.decision,
                "reason": command.reason,
                "ai_latency_ms": f"{ai.latency_ms:.2f}",
                "collision_probs_json": json.dumps(ai.collision_probs, ensure_ascii=True),
                "yolo_labels_json": json.dumps(ai.yolo_labels, ensure_ascii=True),
                "yolo_detections_json": json.dumps(ai.yolo_detections, ensure_ascii=True),
                "command_debug_json": json.dumps(command.debug, ensure_ascii=True),
            }
        )
        self._file.flush()

    def close(self) -> None:
        self._file.close()

