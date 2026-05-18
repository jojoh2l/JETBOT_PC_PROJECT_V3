try:
    from jetbot import Robot
except Exception:
    Robot = None


class RobotDriver:
    def __init__(self):
        if Robot is None:
            raise RuntimeError("jetbot.Robot is not available on this machine")
        self.robot = Robot()

    def set_motors(self, left_pwm: float, right_pwm: float) -> None:
        self.robot.left_motor.value = self._clamp(left_pwm)
        self.robot.right_motor.value = self._clamp(right_pwm)

    def stop(self) -> None:
        self.robot.stop()

    def _clamp(self, value: float) -> float:
        return max(-1.0, min(1.0, float(value)))


driver = RobotDriver()


def set_motors(left_pwm: float, right_pwm: float) -> None:
    driver.set_motors(left_pwm, right_pwm)


def stop() -> None:
    driver.stop()

