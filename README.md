# JetBot PC Project v2

Clean node-based rewrite draft for the JetBot PC project.

This folder is intentionally separate from `jetbot_pc_project`.

## Runtime Flow

```text
CameraNode
  -> AINode
  -> LogicNode
  -> RobotClientNode
  -> CsvLoggerNode
  -> DashboardNode
```

## Safe Defaults

- `mode=idle`
- `send_pwm=false`
- Config is stored in `PC/config/tuning.csv`
- Runtime logs are stored in `PC/logs`
- Model files are stored in `PC/models`

## Start

From `PC/scripts`:

```powershell
python run_pipeline.py
```

## Camera Or Video Source

Set `camera_url` in `PC/config/tuning.csv`, or edit `Camera source` on the dashboard.

Accepted values:

```text
0
http://172.20.10.2:5000/video_feed
C:\Users\LENOVO\Documents\jetbot_pc_project\PC\scripts\20260515_172914.mp4
videos\20260515_172914.mp4
```

For video tests, you can either paste the full MP4 path from the old project or copy MP4 files into:

```text
PC/videos
```

Enable `Loop video` to replay the file when it reaches the end.

## Model Files

Place model files here:

```text
PC/models/best_steering_model_xy.pth
PC/models/best_model_collision.pth
PC/models/best_for_train_traffice_sign.pt
```

You can change the filenames in `PC/config/tuning.csv`.
