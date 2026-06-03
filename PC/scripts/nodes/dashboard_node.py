from __future__ import annotations

import threading
import time
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request

from core.config_store import ConfigManager
from core.shared_state import SharedState


class DashboardNode:
    """Flask dashboard for live state, config tuning, and MJPEG preview."""

    def __init__(self, state: SharedState, config_manager: ConfigManager, pc_dir: Path, stop_callback=None):
        self.state = state
        self.config_manager = config_manager
        self.stop_callback = stop_callback
        self.app = Flask(
            __name__,
            template_folder=str(pc_dir / "templates"),
            static_folder=str(pc_dir / "static"),
        )
        self._register_routes()

    def _register_routes(self) -> None:
        @self.app.route("/")
        def index():
            return render_template("index.html")

        @self.app.route("/api/state")
        def api_state():
            return jsonify(self.state.status_dict())

        @self.app.route("/api/config", methods=["GET", "POST"])
        def api_config():
            if request.method == "POST":
                values = request.get_json(force=True, silent=True) or {}
                return jsonify(self.config_manager.update(values, save=True).to_dict())
            return jsonify(self.config_manager.snapshot().to_dict())

        @self.app.route("/api/stop", methods=["POST"])
        def api_stop():
            config = self.config_manager.update({"mode": "idle", "send_pwm": False}, save=True)
            if self.stop_callback is not None:
                self.stop_callback()
            return jsonify(config.to_dict())

        @self.app.route("/video_feed")
        def video_feed():
            return Response(self._mjpeg_stream("combined"), mimetype="multipart/x-mixed-replace; boundary=frame")

        @self.app.route("/video_feed/<view_name>")
        def named_video_feed(view_name: str):
            return Response(self._mjpeg_stream(view_name), mimetype="multipart/x-mixed-replace; boundary=frame")

    def _mjpeg_stream(self, view_name: str):
        while True:
            frame = self.state.latest_jpeg_for(view_name)
            if frame is not None:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            time.sleep(0.05)

    def run_threaded(self, host: str, port: int) -> threading.Thread:
        thread = threading.Thread(
            target=lambda: self.app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False),
            daemon=True,
        )
        thread.start()
        return thread
