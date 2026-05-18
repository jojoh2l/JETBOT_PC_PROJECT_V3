from __future__ import annotations

import cv2

from core.messages import AIOutput, TuningConfig


class VisualizationNode:
    """Build dashboard frames for each AI view."""

    def render(self, frame, ai: AIOutput, config: TuningConfig) -> dict[str, object]:
        raw = frame.copy()
        road = frame.copy()
        collision = frame.copy()
        yolo = frame.copy()
        combined = frame.copy()

        self._draw_title(raw, "RAW")
        self._draw_title(road, "ROAD")
        self._draw_title(collision, "COLLISION")
        self._draw_title(yolo, "YOLO")
        self._draw_title(combined, "COMBINED")

        self._draw_road(road, ai, config)
        self._draw_collision(collision, ai, config)
        self._draw_yolo(yolo, ai)

        self._draw_road(combined, ai, config)
        self._draw_collision(combined, ai, config, compact=True)
        self._draw_yolo(combined, ai)
        self._draw_runtime(combined, ai)

        return {
            "raw": raw,
            "road": road,
            "collision": collision,
            "yolo": yolo,
            "combined": combined,
        }

    def _draw_title(self, frame, title: str) -> None:
        self._label(frame, title, 16, 32, (255, 255, 255), scale=0.8)

    def _draw_road(self, frame, ai: AIOutput, config: TuningConfig) -> None:
        height, width = frame.shape[:2]
        crop_top = int(height * 0.2)
        cv2.line(frame, (0, crop_top), (width, crop_top), (255, 220, 80), 1)
        cv2.line(frame, (width // 2, crop_top), (width // 2, height), (80, 160, 255), 1)

        if ai.road_x is None or ai.road_y is None:
            self._label(frame, "road: no output", 16, 64, (0, 200, 255))
            return

        point_x = int(ai.road_x * width)
        point_y = int(crop_top + ai.road_y * (height - crop_top))
        target_x = int(config.road_target_x * width)

        cv2.line(frame, (target_x, height), (point_x, point_y), (255, 120, 60), 3)
        cv2.circle(frame, (point_x, point_y), 9, (0, 255, 80), -1)
        cv2.circle(frame, (point_x, point_y), 11, (0, 0, 0), 2)
        self._label(frame, f"road x={ai.road_x:.3f} y={ai.road_y:.3f}", 16, 64, (0, 255, 80))

    def _draw_collision(self, frame, ai: AIOutput, config: TuningConfig, compact: bool = False) -> None:
        if not ai.collision_probs:
            self._label(frame, "collision: no output", 16, 96 if compact else 64, (0, 200, 255))
            return

        label = ai.collision_class or "unknown"
        score = ai.collision_score or 0.0
        color = (0, 255, 80)
        if score >= config.collision_stop_threshold and label != "class_0":
            color = (0, 0, 255)
        elif score >= config.collision_slow_threshold and label != "class_0":
            color = (0, 180, 255)

        y = 96 if compact else 64
        self._label(frame, f"collision: {label} {score:.2f}", 16, y, color)
        if compact:
            return

        bar_x = 16
        bar_w = 220
        for index, (name, prob) in enumerate(sorted(ai.collision_probs.items())):
            top = 96 + index * 26
            fill_w = int(bar_w * prob)
            row_color = color if name == label else (160, 170, 180)
            cv2.rectangle(frame, (bar_x, top), (bar_x + bar_w, top + 16), (50, 60, 70), -1)
            cv2.rectangle(frame, (bar_x, top), (bar_x + fill_w, top + 16), row_color, -1)
            self._label(frame, f"{name}: {prob:.2f}", bar_x + bar_w + 10, top + 14, row_color, scale=0.45)

    def _draw_yolo(self, frame, ai: AIOutput) -> None:
        if not ai.yolo_detections:
            self._label(frame, "yolo: no detections", 16, 128, (0, 200, 255))
            return

        for detection in ai.yolo_detections:
            x1, y1, x2, y2 = [int(value) for value in detection["xyxy"]]
            label = detection["label"]
            confidence = detection["confidence"]
            cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 80, 120), 2)
            self._label(frame, f"{label} {confidence:.2f}", x1, max(y1 - 8, 18), (255, 80, 120), scale=0.5)

        self._label(frame, f"yolo count: {ai.yolo_count}", 16, 128, (255, 80, 120))

    def _draw_runtime(self, frame, ai: AIOutput) -> None:
        height = frame.shape[0]
        self._label(frame, f"AI {ai.latency_ms:.1f} ms", 16, height - 18, (220, 220, 220), scale=0.5)

    def _label(self, frame, text: str, x: int, y: int, color: tuple[int, int, int], scale: float = 0.6) -> None:
        cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 2, cv2.LINE_AA)

