from __future__ import annotations

import time
from pathlib import Path

from core.config_store import ConfigManager, CsvConfigStore
from core.shared_state import SharedState
from nodes.ai_node import AINode
from nodes.camera_node import CameraNode
from nodes.dashboard_node import DashboardNode
from nodes.logger_node import CsvLoggerNode
from nodes.logic_node import LogicNode
from nodes.robot_client_node import RobotClientNode
from nodes.visualization_node import VisualizationNode


class PipelineRuntime:
    def __init__(self):
        self.scripts_dir = Path(__file__).resolve().parent
        self.pc_dir = self.scripts_dir.parent

        self.config_manager = ConfigManager(CsvConfigStore(self.pc_dir / "config" / "tuning.csv"))
        config = self._resolve_paths(self.config_manager.snapshot())

        self.state = SharedState()
        self.camera = CameraNode(config.camera_url, config.video_loop)
        self.ai = AINode(config)
        self.logic = LogicNode()
        self.robot = RobotClientNode(config.robot_url)
        self.dashboard = DashboardNode(self.state, self.config_manager, self.pc_dir, stop_callback=self.robot.stop)
        self.logger = CsvLoggerNode(config.log_dir)
        self.visualizer = VisualizationNode()
        self.running = False

    def run(self) -> None:
        config = self._resolve_paths(self.config_manager.snapshot())
        self.dashboard.run_threaded(config.dashboard_host, config.dashboard_port)
        self.running = True
        self.state.update_status(running=True)

        last_frame_time = time.time()
        try:
            while self.running:
                loop_start = time.time()
                config = self._resolve_paths(self.config_manager.snapshot())
                self.robot.update_config(config)
                self.camera.update_source(config.camera_url, config.video_loop)

                try:
                    packet = self.camera.read()
                except RuntimeError as exc:
                    self.state.update_status(running=True, last_error=str(exc))
                    time.sleep(0.5)
                    continue

                if packet is None:
                    time.sleep(0.05)
                    continue

                self.state.update_frame(
                    packet.frame,
                    jpeg_quality=config.dashboard_jpeg_quality,
                    scale=config.dashboard_scale,
                )

                ai_output = self.ai.predict(packet, config)
                command = self.logic.decide(ai_output, config)

                last_error = self.ai.last_model_error
                try:
                    self.robot.send(command, config)
                except RuntimeError as exc:
                    last_error = str(exc)

                self.logger.write(ai_output, command, config)
                frames = self.visualizer.render(packet.frame, ai_output, config)
                self.state.update_frames(
                    frames,
                    jpeg_quality=config.dashboard_jpeg_quality,
                    scale=config.dashboard_scale,
                )

                now = time.time()
                fps = 1.0 / max(now - last_frame_time, 1e-3)
                last_frame_time = now
                self.state.update_status(
                    running=True,
                    frame_id=packet.frame_id,
                    fps=fps,
                    frame_age_ms=(now - packet.timestamp) * 1000.0,
                    last_error=last_error,
                    ai=ai_output.to_dict(),
                    command=command.to_dict(),
                )

                target_period = 1.0 / max(config.loop_hz, 1.0)
                time.sleep(max(target_period - (time.time() - loop_start), 0.0))
        finally:
            self.running = False
            self.state.update_status(running=False)
            self.robot.stop()
            time.sleep(0.05)
            self.camera.stop()
            self.logger.close()

    def _resolve_paths(self, config):
        config.camera_url = self._resolve_source(config.camera_url)
        config.road_model_path = self._resolve_pc_path(config.road_model_path)
        config.collision_model_path = self._resolve_pc_path(config.collision_model_path)
        config.yolo_model_path = self._resolve_pc_path(config.yolo_model_path)
        config.log_dir = self._resolve_pc_path(config.log_dir)
        return config

    def _resolve_source(self, value: str) -> str:
        source = str(value).strip()
        lowered = source.lower()
        if source.isdigit() or lowered.startswith(("http://", "https://", "rtsp://")):
            return source

        path = Path(source)
        if path.is_absolute():
            return str(path)

        direct_path = (self.pc_dir / path).resolve()
        if direct_path.exists():
            return str(direct_path)

        if len(path.parts) == 1:
            video_path = (self.pc_dir / "videos" / path).resolve()
            if video_path.exists():
                return str(video_path)

        return str(direct_path)

    def _resolve_pc_path(self, value: str) -> str:
        path = Path(value)
        if path.is_absolute():
            return str(path)

        direct_path = (self.pc_dir / path).resolve()
        if direct_path.exists():
            return str(direct_path)

        if len(path.parts) == 1:
            models_path = (self.pc_dir / "models" / path).resolve()
            if models_path.exists():
                return str(models_path)

        return str(direct_path)


if __name__ == "__main__":
    PipelineRuntime().run()
