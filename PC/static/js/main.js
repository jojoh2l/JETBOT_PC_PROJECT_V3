const configFields = [
  "camera_url",
  "video_loop",
  "loop_hz",
  "mode",
  "send_pwm",
  "enable_road",
  "enable_collision",
  "enable_yolo",
  "base_pwm",
  "max_pwm",
  "road_target_x",
  "road_deadzone",
  "pid_kp",
  "pid_ki",
  "pid_kd",
  "collision_stop_threshold",
  "collision_slow_threshold",
  "yolo_confidence",
  "manual_left_pwm",
  "manual_right_pwm",
];

function fieldValue(id) {
  const element = document.getElementById(id);
  if (element.type === "checkbox") {
    return element.checked;
  }
  return element.value;
}

function setField(id, value) {
  const element = document.getElementById(id);
  if (!element) {
    return;
  }
  if (element.type === "checkbox") {
    element.checked = Boolean(value);
  } else {
    element.value = value;
  }
}

async function loadConfig() {
  const config = await fetch("/api/config").then((response) => response.json());
  configFields.forEach((id) => setField(id, config[id]));
}

async function saveConfig() {
  const payload = {};
  configFields.forEach((id) => {
    payload[id] = fieldValue(id);
  });

  const response = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const config = await response.json();
  configFields.forEach((id) => setField(id, config[id]));
}

async function stopBot() {
  await fetch("/api/stop", { method: "POST" });
  await loadConfig();
}

async function pollState() {
  const state = await fetch("/api/state").then((response) => response.json());
  document.getElementById("stateBox").textContent = JSON.stringify(state, null, 2);
  document.getElementById("fpsBadge").textContent = `${state.fps.toFixed(1)} FPS`;
  document.getElementById("statusLine").textContent =
    `${state.running ? "running" : "stopped"} | frame ${state.frame_id} | ${state.command?.decision || "idle"}`;
}

document.getElementById("saveButton").addEventListener("click", saveConfig);
document.getElementById("reloadButton").addEventListener("click", loadConfig);
document.getElementById("stopButton").addEventListener("click", stopBot);

loadConfig();
setInterval(pollState, 500);
