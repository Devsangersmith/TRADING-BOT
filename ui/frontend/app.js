async function refresh() {
  const state = await (await fetch("/api/state")).json();
  document.getElementById("health").textContent = state.connection_health ? "healthy" : "offline";
  document.getElementById("dry").textContent = state.dry_run ? "ON" : "OFF";
  document.getElementById("session").textContent = state.utc_session_active ? "active" : "outside";
  const drawdown = Math.max(0, Number(state.daily_drawdown_pct || 0));
  document.getElementById("drawdown").style.width = `${Math.min(drawdown, 100)}%`;
  document.getElementById("drawdownText").textContent = `${drawdown.toFixed(2)}%`;
  document.getElementById("positions").textContent = JSON.stringify(state.active_positions || [], null, 2);
  document.getElementById("signals").textContent = JSON.stringify({
    last_signal: state.last_signal,
    last_rejection_reason: state.last_rejection_reason
  }, null, 2);
}

async function loadLogs() {
  const correlation = document.getElementById("correlation").value.trim();
  const query = correlation ? `?correlation_id=${encodeURIComponent(correlation)}` : "";
  const response = await (await fetch(`/api/logs${query}`)).json();
  document.getElementById("logs").textContent = JSON.stringify(response.logs || [], null, 2);
}

async function sendControl() {
  const token = document.getElementById("controlToken").value;
  const action = document.getElementById("controlAction").value;
  const confirm = document.getElementById("confirm").checked;
  const response = await fetch("/api/control", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": `Bearer ${token}`
    },
    body: JSON.stringify({ action, confirm })
  });
  alert(response.status === 200 ? "Control request accepted" : `Control rejected: ${response.status}`);
}

refresh();
setInterval(refresh, 3000);
