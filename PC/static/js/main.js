const configFields = [
  "camera_url",
  "video_loop",
  "loop_hz",
  "mode",
  "send_pwm",
  "robot_url",
  "robot_transport",
  "robot_udp_port",
  "enable_road",
  "enable_collision",
  "enable_yolo",
  "mission_crosswalk_arm_y",
  "mission_crosswalk_trigger_y",
  "mission_stop_trigger_y",
  "mission_stop_area_ratio",
  "mission_stop_seconds",
  "mission_turn_seconds",
  "mission_sign_cooldown",
  "base_pwm",
  "max_pwm",
  "road_target_x",
  "road_deadzone",
  "pid_kp",
  "pid_ki",
  "pid_kd",
  "collision_stop_threshold",
  "collision_slow_threshold",
  "recovery_reverse_turn_seconds",
  "recovery_reverse_seconds",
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
    `${state.running ? "running" : "stopped"} | frame ${state.frame_id} | age ${formatNumber(state.frame_age_ms, 0)} ms | ${state.command?.decision || "idle"}`;
  updateMetrics(state);
}

function updateMetrics(state) {
  const ai = state.ai || {};
  const command = state.command || {};
  const debug = command.debug || {};

  setText("latencyBadge", `${formatNumber(ai.latency_ms, 1)} ms`);
  setText("metricRoadPoint", `${formatNumber(ai.road_x, 3)} / ${formatNumber(ai.road_y, 3)}`);
  setText("metricFrameAge", `${formatNumber(state.frame_age_ms, 0)} ms`);
  setText("metricTargetX", formatNumber(debug.target_x, 3));
  setText("metricError", formatNumber(debug.error, 4));
  setText("metricSteer", formatNumber(debug.steer, 4));
  setText("metricPidGains", `${formatNumber(debug.kp, 3)} / ${formatNumber(debug.ki, 3)} / ${formatNumber(debug.kd, 3)}`);
  setText(
    "metricPidTerms",
    `${formatNumber(debug.p_term, 4)} / ${formatNumber(debug.i_term, 4)} / ${formatNumber(debug.d_term, 4)}`
  );

  setText("metricCollisionClass", ai.collision_class || "-");
  setText("metricCollisionScore", formatNumber(ai.collision_score, 3));
  setText("metricDecision", command.decision || "-");
  setText("metricReason", command.reason || "-");

  setText("metricPwm", `${formatNumber(command.left_pwm, 3)} / ${formatNumber(command.right_pwm, 3)}`);
  setText("metricRawPwm", `${formatNumber(debug.raw_left_pwm, 3)} / ${formatNumber(debug.raw_right_pwm, 3)}`);
  setText("metricSendPwm", command.send_pwm ? "ON" : "OFF");
  setText("metricRecovery", formatRecovery(debug));

  setText("metricYoloCount", String(ai.yolo_count ?? 0));
  setText("metricYoloLabels", Array.isArray(ai.yolo_labels) && ai.yolo_labels.length ? ai.yolo_labels.join(", ") : "-");
  setText("metricSignFlag", Array.isArray(debug.mission_queue) && debug.mission_queue.length ? debug.mission_queue.join(" > ") : "-");
  setText("metricCrosswalk", formatCrosswalk(debug));
}

function setText(id, value) {
  const element = document.getElementById(id);
  if (element) {
    element.textContent = value;
  }
}

function formatNumber(value, digits) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return Number(value).toFixed(digits);
}

function formatRecovery(debug) {
  if (debug.control !== "timed_action") {
    return "-";
  }
  return `${formatNumber(debug.remaining_sec, 2)} s`;
}

function formatCrosswalk(debug) {
  const crosswalk = debug.best_crosswalk || {};
  const centerY = formatNumber(crosswalk.center_y_norm, 2);
  const bottomY = formatNumber(crosswalk.bottom_y_norm, 2);
  return `${debug.crosswalk_phase || "-"} | y ${centerY}/${bottomY}`;
}

document.getElementById("saveButton").addEventListener("click", saveConfig);
document.getElementById("reloadButton").addEventListener("click", loadConfig);
document.getElementById("stopButton").addEventListener("click", stopBot);

loadConfig();
setInterval(pollState, 500);
