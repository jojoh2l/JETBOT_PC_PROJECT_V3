from __future__ import annotations

import time

from core.messages import AIOutput, FramePacket, TuningConfig


class AINode:
    """
    Run AI models and combine their outputs.

    This node intentionally hides model details from the rest of the system.
    If `ai_brain_v3.py` is added later, this node will use it automatically.
    """

    def __init__(self, config: TuningConfig):
        self.road_ai = None
        self.collision_ai = None
        self.yolo_ai = None
        self.last_model_error = ""
        self.last_load_attempt = 0.0
        self._load_models(config)

    def _load_models(self, config: TuningConfig) -> None:
        self.last_load_attempt = time.time()
        try:
            from ai_brain_v3 import CollisionAvoidanceAI, ObjectDetectionAI, RoadFollowingAI
        except Exception as exc:
            self.last_model_error = f"ai_brain_v3 import failed: {exc}"
            return

        errors: list[str] = []
        if config.enable_road:
            try:
                self.road_ai = RoadFollowingAI(model_path=config.road_model_path)
            except Exception as exc:
                errors.append(f"road model: {exc}")

        if config.enable_collision:
            try:
                self.collision_ai = CollisionAvoidanceAI(model_path=config.collision_model_path)
            except Exception as exc:
                errors.append(f"collision model: {exc}")

        if config.enable_yolo:
            try:
                self.yolo_ai = ObjectDetectionAI(model_path=config.yolo_model_path)
            except Exception as exc:
                errors.append(f"yolo model: {exc}")

        self.last_model_error = "; ".join(errors)

    def predict(self, packet: FramePacket, config: TuningConfig) -> AIOutput:
        start = time.time()
        output = AIOutput(frame_id=packet.frame_id, timestamp=packet.timestamp)

        errors: list[str] = []
        self._retry_missing_models(config)

        if config.enable_road and self.road_ai is not None:
            try:
                output.road_x, output.road_y = self.road_ai.predict(packet.frame)
            except Exception as exc:
                errors.append(f"road predict: {exc}")

        if config.enable_collision and self.collision_ai is not None:
            try:
                probs = self.collision_ai.predict(packet.frame)
                output.collision_probs = probs
                if probs:
                    output.collision_class = max(probs, key=probs.get)
                    output.collision_score = probs[output.collision_class]
            except Exception as exc:
                errors.append(f"collision predict: {exc}")

        if config.enable_yolo and self.yolo_ai is not None:
            try:
                result = self.yolo_ai.predict(packet.frame, conf=config.yolo_confidence)
                output.yolo_count = len(result.boxes)
                names = getattr(result, "names", {})
                cls_values = result.boxes.cls.detach().cpu().tolist() if len(result.boxes) else []
                output.yolo_labels = [str(names.get(int(class_id), int(class_id))) for class_id in cls_values]
                output.yolo_detections = self._extract_yolo_detections(result, names)
            except Exception as exc:
                errors.append(f"yolo predict: {exc}")

        if errors:
            self.last_model_error = "; ".join(errors)
        output.latency_ms = (time.time() - start) * 1000.0
        return output

    def _retry_missing_models(self, config: TuningConfig) -> None:
        missing_model = (
            (config.enable_road and self.road_ai is None)
            or (config.enable_collision and self.collision_ai is None)
            or (config.enable_yolo and self.yolo_ai is None)
        )
        if missing_model and time.time() - self.last_load_attempt > 2.0:
            self._load_models(config)

    def _extract_yolo_detections(self, result, names) -> list[dict]:
        if not len(result.boxes):
            return []

        frame_height, frame_width = getattr(result, "orig_shape", (0, 0))[:2]
        frame_area = max(float(frame_width * frame_height), 1.0)
        boxes = result.boxes.xyxy.detach().cpu().tolist()
        classes = result.boxes.cls.detach().cpu().tolist()
        confidences = result.boxes.conf.detach().cpu().tolist()
        detections = []

        for box, class_id, confidence in zip(boxes, classes, confidences):
            class_index = int(class_id)
            x1, y1, x2, y2 = [float(value) for value in box]
            width = max(x2 - x1, 0.0)
            height = max(y2 - y1, 0.0)
            center_x = x1 + width / 2.0
            center_y = y1 + height / 2.0
            detections.append(
                {
                    "xyxy": [x1, y1, x2, y2],
                    "class_id": class_index,
                    "label": str(names.get(class_index, class_index)),
                    "confidence": float(confidence),
                    "center_x_norm": center_x / frame_width if frame_width else None,
                    "center_y_norm": center_y / frame_height if frame_height else None,
                    "top_y_norm": y1 / frame_height if frame_height else None,
                    "bottom_y_norm": y2 / frame_height if frame_height else None,
                    "area_ratio": (width * height) / frame_area,
                }
            )
        return detections
