from stream_video2 import app, fetch_frames, video_feed


if __name__ == "__main__":
    import threading

    threading.Thread(target=fetch_frames, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, threaded=True, debug=False, use_reloader=False)

