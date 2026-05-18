from __future__ import annotations

import threading
import time

import cv2
from flask import Flask, Response, jsonify, request

import move_jetbot

app = Flask(__name__)

output_frame: bytes | None = None
frame_lock = threading.Lock()
running = True
new_frame_available = False
last_command_time = time.time()


def gstreamer_pipeline() -> str:
    return (
        "nvarguscamerasrc ! "
        "video/x-raw(memory:NVMM), width=(int)816, height=(int)616, "
        "format=(string)NV12, framerate=(fraction)21/1 ! "
        "nvvidconv flip-method=0 ! "
        "video/x-raw, width=(int)640, height=(int)480, format=(string)BGRx ! "
        "videoconvert ! video/x-raw, format=(string)BGR ! "
        "appsink drop=True"
    )


def fetch_frames() -> None:
    global output_frame, new_frame_available
    cap = cv2.VideoCapture(gstreamer_pipeline(), cv2.CAP_GSTREAMER)
    try:
        while running:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.01)
                continue

            encoded, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if encoded:
                with frame_lock:
                    output_frame = buffer.tobytes()
                    new_frame_available = True
    finally:
        cap.release()


def generate_frames():
    global new_frame_available
    while running:
        if not new_frame_available:
            time.sleep(0.001)
            continue

        with frame_lock:
            frame = output_frame
            new_frame_available = False

        if frame is not None:
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"


@app.route("/video_feed")
def video_feed():
    return Response(generate_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/motor", methods=["POST"])
def motor_control():
    global last_command_time
    data = request.get_json(force=True, silent=True) or {}
    left = float(data.get("left", 0.0))
    right = float(data.get("right", 0.0))

    move_jetbot.set_motors(left, right)
    last_command_time = time.time()
    return jsonify(ok=True, left=left, right=right)


@app.route("/stop", methods=["POST"])
def stop_robot():
    move_jetbot.stop()
    return jsonify(ok=True)


def watchdog() -> None:
    while running:
        if time.time() - last_command_time > 0.5:
            move_jetbot.stop()
        time.sleep(0.1)


if __name__ == "__main__":
    threading.Thread(target=fetch_frames, daemon=True).start()
    threading.Thread(target=watchdog, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, threaded=True, debug=False, use_reloader=False)

