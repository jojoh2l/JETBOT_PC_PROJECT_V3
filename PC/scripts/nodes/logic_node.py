from __future__ import annotations

import time

from core.messages import AIOutput, ControlCommand, TuningConfig


class LogicNode:
    """
    Convert AI output into PWM.

    Priority:
    1. idle/manual
    2. currently active timed action
    3. collision recovery
    4. queued mission from YOLO signs
    5. road PID
    """

    def __init__(self):
        self.prev_error = 0.0
        self.integral = 0.0
        self.prev_time = time.time()
        self.pid_ready = False

        self.recovery_until = 0.0
        self.recovery_left_pwm = 0.0
        self.recovery_right_pwm = 0.0
        self.recovery_decision = ""
        self.recovery_reason = ""

        self.mission_queue: list[str] = []
        self.visible_missions: set[str] = set()
        self.last_added_mission: str | None = None
        self.last_added_time = 0.0
        self.crosswalk_phase = "waiting_first"

    def decide(self, ai: AIOutput, config: TuningConfig) -> ControlCommand:
        if config.mode == "idle":
            self.reset()
            return ControlCommand(0.0, 0.0, "idle", "mode is idle", config.send_pwm, {"mode": config.mode})

        if config.mode == "manual":
            return ControlCommand(
                self._clamp(config.manual_left_pwm, config.max_pwm),
                self._clamp(config.manual_right_pwm, config.max_pwm),
                "manual",
                "manual pwm from dashboard",
                config.send_pwm,
                {
                    "manual_left_pwm": config.manual_left_pwm,
                    "manual_right_pwm": config.manual_right_pwm,
                    "max_pwm": config.max_pwm,
                    "mission_queue": list(self.mission_queue),
                    "crosswalk_phase": self.crosswalk_phase,
                },
            )

        if config.mode != "auto":
            self.reset()
            return ControlCommand(0.0, 0.0, "unknown_mode", config.mode, config.send_pwm, {"mode": config.mode})

        self._update_yolo_memory(ai, config)

        recovery = self._active_recovery(config)
        if recovery is not None:
            return recovery

        collision_command = self._collision_recovery(ai, config)
        if collision_command is not None:
            return collision_command

        mission_command = self._mission_command_if_ready(ai, config)
        if mission_command is not None:
            return mission_command

        if ai.road_x is None:
            self.reset_pid()
            return ControlCommand(0.0, 0.0, "hold", "no road output", config.send_pwm, {"road_x": None})

        return self._road_pid(ai, config)

    def _road_pid(self, ai: AIOutput, config: TuningConfig) -> ControlCommand:
        now = time.time()
        dt = max(now - self.prev_time, 1e-3)
        self.prev_time = now

        error = ai.road_x - config.road_target_x
        if abs(error) < config.road_deadzone:
            error = 0.0

        self.integral += error * dt
        derivative = (error - self.prev_error) / dt if self.pid_ready else 0.0
        self.prev_error = error
        self.pid_ready = True

        p_term = config.pid_kp * error
        i_term = config.pid_ki * self.integral
        d_term = config.pid_kd * derivative
        steer = p_term + i_term + d_term
        base_pwm = config.base_pwm

        raw_left = base_pwm + steer
        raw_right = base_pwm - steer
        left = self._clamp(raw_left, config.max_pwm)
        right = self._clamp(raw_right, config.max_pwm)
        debug = self._base_debug(ai)
        debug.update(
            {
                "control": "road_pid",
                "road_x": ai.road_x,
                "road_y": ai.road_y,
                "target_x": config.road_target_x,
                "error": error,
                "integral": self.integral,
                "derivative": derivative,
                "kp": config.pid_kp,
                "ki": config.pid_ki,
                "kd": config.pid_kd,
                "p_term": p_term,
                "i_term": i_term,
                "d_term": d_term,
                "steer": steer,
                "base_pwm": base_pwm,
                "raw_left_pwm": raw_left,
                "raw_right_pwm": raw_right,
                "left_pwm": left,
                "right_pwm": right,
                "max_pwm": config.max_pwm,
            }
        )
        return ControlCommand(left, right, "road_pid", f"error={error:.3f}, steer={steer:.3f}", config.send_pwm, debug)

    def _collision_recovery(self, ai: AIOutput, config: TuningConfig) -> ControlCommand | None:
        if ai.collision_class in (None, "class_0") or ai.collision_score is None:
            return None
        if ai.collision_score < config.collision_slow_threshold:
            return None

        lane_side = self._lane_recovery_side(ai, config)
        collision_class = ai.collision_class
        if collision_class == "class_1":
            return self._start_reverse_turn("left", config, "recover_class_1", "left bias: reverse and turn left", ai)
        if collision_class == "class_2":
            return self._start_reverse_turn("right", config, "recover_class_2", "right bias: reverse and turn right", ai)
        if collision_class == "class_3":
            return self._start_reverse_turn(
                lane_side,
                config,
                "recover_class_3",
                f"outside curve: reverse and turn {lane_side}",
                ai,
            )
        if collision_class == "class_4":
            return self._start_reverse_turn("right", config, "recover_class_4", "outer junction edge: turn right", ai)
        if collision_class == "class_5":
            return self._start_reverse(config, "recover_class_5", "inner junction corner: reverse back to lane", ai=ai)

        return None

    def _active_recovery(self, config: TuningConfig) -> ControlCommand | None:
        if time.time() >= self.recovery_until:
            return None
        return ControlCommand(
            self._clamp(self.recovery_left_pwm, config.max_pwm),
            self._clamp(self.recovery_right_pwm, config.max_pwm),
            self.recovery_decision,
            self.recovery_reason,
            config.send_pwm,
            {
                "control": "timed_action",
                "remaining_sec": max(self.recovery_until - time.time(), 0.0),
                "left_pwm": self.recovery_left_pwm,
                "right_pwm": self.recovery_right_pwm,
                "mission_queue": list(self.mission_queue),
                "crosswalk_phase": self.crosswalk_phase,
            },
        )

    def _start_reverse_turn(
        self,
        side: str,
        config: TuningConfig,
        decision: str,
        reason: str,
        ai: AIOutput | None = None,
        duration: float | None = None,
    ) -> ControlCommand:
        if duration is None:
            duration = config.recovery_reverse_turn_seconds
        reverse_pwm = -min(max(config.base_pwm, 0.12), config.max_pwm)
        turn_pwm = min(max(config.base_pwm * 0.65, 0.10), config.max_pwm)
        if side == "left":
            left_pwm = -turn_pwm
            right_pwm = reverse_pwm
        else:
            left_pwm = reverse_pwm
            right_pwm = -turn_pwm
        return self._start_timed_pwm(left_pwm, right_pwm, duration, decision, reason, config, ai)

    def _start_reverse(
        self,
        config: TuningConfig,
        decision: str,
        reason: str,
        duration: float | None = None,
        ai: AIOutput | None = None,
    ) -> ControlCommand:
        if duration is None:
            duration = config.recovery_reverse_seconds
        reverse_pwm = -min(max(config.base_pwm, 0.12), config.max_pwm)
        return self._start_timed_pwm(reverse_pwm, reverse_pwm, duration, decision, reason, config, ai)

    def _start_forward_turn(
        self,
        side: str,
        config: TuningConfig,
        decision: str,
        reason: str,
        ai: AIOutput | None = None,
    ) -> ControlCommand:
        base_pwm = min(max(config.base_pwm, 0.12), config.max_pwm)
        pivot_pwm = min(max(config.base_pwm * 0.25, 0.06), config.max_pwm)
        if side == "left":
            left_pwm = pivot_pwm
            right_pwm = base_pwm
        else:
            left_pwm = base_pwm
            right_pwm = pivot_pwm
        return self._start_timed_pwm(left_pwm, right_pwm, config.mission_turn_seconds, decision, reason, config, ai)

    def _start_timed_pwm(
        self,
        left_pwm: float,
        right_pwm: float,
        duration: float,
        decision: str,
        reason: str,
        config: TuningConfig,
        ai: AIOutput | None = None,
    ) -> ControlCommand:
        self.reset_pid()
        self.recovery_left_pwm = left_pwm
        self.recovery_right_pwm = right_pwm
        self.recovery_decision = decision
        self.recovery_reason = reason
        self.recovery_until = time.time() + duration
        command = self._active_recovery(config)
        if command is not None:
            if ai is not None:
                command.debug.update(self._base_debug(ai))
            return command
        return ControlCommand(0.0, 0.0, decision, reason, config.send_pwm, self._base_debug(ai))

    def _update_yolo_memory(self, ai: AIOutput, config: TuningConfig) -> None:
        seen_missions: set[str] = set()
        for detection in ai.yolo_detections:
            mission = self._mission_from_label(str(detection.get("label", "")))
            if mission is not None:
                seen_missions.add(mission)
                if mission not in self.visible_missions:
                    self._add_mission(mission, config)
        self.visible_missions = seen_missions

    def _mission_from_label(self, raw_label: str) -> str | None:
        label = raw_label.lower().replace("-", "_").replace(" ", "_")
        if "left" in label:
            return "left"
        if "right" in label:
            return "right"
        if "stop" in label:
            return "stop"
        return None

    def _add_mission(self, mission: str, config: TuningConfig) -> None:
        now = time.time()
        if mission in self.mission_queue:
            return
        if mission == self.last_added_mission and now - self.last_added_time < config.mission_sign_cooldown:
            return
        self.mission_queue.append(mission)
        self.last_added_mission = mission
        self.last_added_time = now

    def _mission_command_if_ready(self, ai: AIOutput, config: TuningConfig) -> ControlCommand | None:
        if not self.mission_queue:
            self.crosswalk_phase = "waiting_first"
            return None

        mission = self.mission_queue[0]
        if mission == "stop":
            stop_detection = self._best_detection(ai, ("stop",))
            if stop_detection is None:
                return None
            center_y = self._float_or_zero(stop_detection.get("center_y_norm"))
            area_ratio = self._float_or_zero(stop_detection.get("area_ratio"))
            if center_y >= config.mission_stop_trigger_y or area_ratio >= config.mission_stop_area_ratio:
                self.mission_queue.pop(0)
                self.crosswalk_phase = "waiting_first"
                return self._start_timed_pwm(
                    0.0,
                    0.0,
                    config.mission_stop_seconds,
                    "mission_stop",
                    f"stop trigger center_y={center_y:.2f}, area={area_ratio:.3f}",
                    config,
                    ai,
                )
            return None

        crosswalk = self._best_detection(ai, ("cross", "zebra"))
        if crosswalk is None:
            if self.crosswalk_phase == "armed_wait_clear":
                self.crosswalk_phase = "waiting_second"
            return None

        center_y = self._float_or_zero(crosswalk.get("center_y_norm"))
        bottom_y = self._float_or_zero(crosswalk.get("bottom_y_norm"))
        if self.crosswalk_phase == "waiting_first":
            if bottom_y >= config.mission_crosswalk_arm_y or center_y >= config.mission_crosswalk_arm_y:
                self.crosswalk_phase = "armed_wait_clear"
            return None

        if self.crosswalk_phase == "waiting_second" and center_y >= config.mission_crosswalk_trigger_y:
            self.mission_queue.pop(0)
            self.crosswalk_phase = "waiting_first"
            if mission == "left":
                return self._start_forward_turn("left", config, "mission_left", "second crosswalk trigger", ai)
            if mission == "right":
                return self._start_forward_turn("right", config, "mission_right", "second crosswalk trigger", ai)

        return None

    def _best_detection(self, ai: AIOutput, label_keywords: tuple[str, ...]) -> dict | None:
        matches = []
        for detection in ai.yolo_detections:
            label = str(detection.get("label", "")).lower().replace("-", "_").replace(" ", "_")
            if any(keyword in label for keyword in label_keywords):
                matches.append(detection)
        if not matches:
            return None
        return max(matches, key=lambda item: self._float_or_zero(item.get("confidence")))

    def _base_debug(self, ai: AIOutput | None = None) -> dict:
        debug = {
            "mission_queue": list(self.mission_queue),
            "visible_missions": sorted(self.visible_missions),
            "crosswalk_phase": self.crosswalk_phase,
            "last_added_mission": self.last_added_mission,
        }
        if ai is not None:
            debug.update(
                {
                    "collision_class": ai.collision_class,
                    "collision_score": ai.collision_score,
                    "best_crosswalk": self._best_detection(ai, ("cross", "zebra")),
                    "best_stop": self._best_detection(ai, ("stop",)),
                }
            )
        return debug

    def _lane_recovery_side(self, ai: AIOutput, config: TuningConfig) -> str:
        if ai.road_x is None:
            return "right"
        if ai.road_x < config.road_target_x - config.road_deadzone:
            return "left"
        return "right"

    def _float_or_zero(self, value) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    def _clamp(self, value: float, limit: float) -> float:
        return max(-limit, min(limit, value))

    def reset(self) -> None:
        self.reset_pid()
        self.recovery_until = 0.0
        self.recovery_left_pwm = 0.0
        self.recovery_right_pwm = 0.0
        self.recovery_decision = ""
        self.recovery_reason = ""
        self.mission_queue = []
        self.visible_missions = set()
        self.last_added_mission = None
        self.last_added_time = 0.0
        self.crosswalk_phase = "waiting_first"

    def reset_pid(self) -> None:
        self.prev_error = 0.0
        self.integral = 0.0
        self.prev_time = time.time()
        self.pid_ready = False
