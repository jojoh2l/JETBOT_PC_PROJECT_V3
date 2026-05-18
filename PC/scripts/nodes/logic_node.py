from __future__ import annotations

import time

from core.messages import AIOutput, ControlCommand, TuningConfig


class LogicNode:
    """
    Convert AI output into PWM.

    Put robot behavior here only. The control policy is intentionally small for
    now because the final driving logic is still undecided.
    """

    def __init__(self):
        self.prev_error = 0.0
        self.integral = 0.0
        self.prev_time = time.time()

    def decide(self, ai: AIOutput, config: TuningConfig) -> ControlCommand:
        if config.mode == "idle":
            self.reset()
            return ControlCommand(0.0, 0.0, "idle", "mode is idle", config.send_pwm)

        if config.mode == "manual":
            return ControlCommand(
                self._clamp(config.manual_left_pwm, config.max_pwm),
                self._clamp(config.manual_right_pwm, config.max_pwm),
                "manual",
                "manual pwm from dashboard",
                config.send_pwm,
            )

        if config.mode != "auto":
            self.reset()
            return ControlCommand(0.0, 0.0, "unknown_mode", config.mode, config.send_pwm)

        if self._collision_should_stop(ai, config):
            self.reset()
            return ControlCommand(0.0, 0.0, "stop", "collision threshold", config.send_pwm)

        if ai.road_x is None:
            self.reset()
            return ControlCommand(0.0, 0.0, "hold", "no road output", config.send_pwm)

        return self._road_pid(ai, config)

    def _road_pid(self, ai: AIOutput, config: TuningConfig) -> ControlCommand:
        now = time.time()
        dt = max(now - self.prev_time, 1e-3)
        self.prev_time = now

        error = ai.road_x - config.road_target_x
        if abs(error) < config.road_deadzone:
            error = 0.0

        self.integral += error * dt
        derivative = (error - self.prev_error) / dt
        self.prev_error = error

        steer = (config.pid_kp * error) + (config.pid_ki * self.integral) + (config.pid_kd * derivative)
        base_pwm = config.base_pwm

        if self._collision_should_slow(ai, config):
            base_pwm *= config.slow_pwm_scale

        left = self._clamp(base_pwm + steer, config.max_pwm)
        right = self._clamp(base_pwm - steer, config.max_pwm)
        return ControlCommand(left, right, "road_pid", f"error={error:.3f}, steer={steer:.3f}", config.send_pwm)

    def _collision_should_stop(self, ai: AIOutput, config: TuningConfig) -> bool:
        if ai.collision_score is None:
            return False
        return ai.collision_class != "class_0" and ai.collision_score >= config.collision_stop_threshold

    def _collision_should_slow(self, ai: AIOutput, config: TuningConfig) -> bool:
        if ai.collision_score is None:
            return False
        return ai.collision_class != "class_0" and ai.collision_score >= config.collision_slow_threshold

    def _clamp(self, value: float, limit: float) -> float:
        return max(-limit, min(limit, value))

    def reset(self) -> None:
        self.prev_error = 0.0
        self.integral = 0.0
        self.prev_time = time.time()

