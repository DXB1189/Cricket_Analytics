const DEFAULT_ICON = "https://cdn-icons-png.flaticon.com/512/166/166344.png";
let matches = [];
let players = [];
let pickedIds = [];
let pending = null;
let onSaved = null;

const $ = (id) => document.getElementById(id);

function activeMatch() {
  return matches.find((m) => m.id === $("matchSelect").value) || null;
}

function updateLiveAndTeams() {
  const m = activeMatch();
  const apiGroup = $("apiTeamsGroup");
  apiGroup.innerHTML = "";
  if (!m) return;

  const fmt = (m.matchType || "MATCH").toUpperCase();
  const scores = (m.score || []).map((s) => `${s.inning || "Inn"}: ${s.r ?? 0}/${s.w ?? 0} (${s.o ?? 0} ov)`).join(" | ");
  $("matchMeta").textContent = `${m.name} • ${fmt}`;
  $("liveScoreBox").textContent = `[${fmt}] ${m.status || "Live"} — ${scores || "Scorecard not started yet"}`;

  (m.teams || []).forEach((t) => {
    const opt = document.createElement("option");
    opt.value = t;
    opt.textContent = `${t} (Match API)`;
    apiGroup.appendChild(opt);
  });
}

async function loadMatches() {
  matches = await (await fetch("/api/matches")).json();
  $("matchSelect").innerHTML = '<option value="">Choose match...</option>' +
    matches.map((m) => `<option value="${m.id}">${m.name} (${(m.matchType || "").toUpperCase()})</option>`).join("");
}

async function showPlayerGraph(p) {
  $("singlePlayerTitle").textContent = `${p.name} • ${p.team} • ${p.role}`;
  const res = await fetch("/api/player-graph", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ player: p })
  });
  const data = await res.json();
  if (data.chart) $("singleChartOut").innerHTML = `<img src="${data.chart}" alt="${p.name} stats">`;
}

async function runFullAnalysis() {
  const xi = players.filter((p) => pickedIds.includes(p.id));
  if (!xi.length) return;
  const m = activeMatch();
  const res = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ xi, match_type: m ? m.matchType : "MATCH", metric: $("metricSelect").value })
  });
  const data = await res.json();
  if (data.error) return ($("statusLine").textContent = data.error);
  $("statusLine").textContent = data.message;
  $("totalRuns").textContent = data.total_runs;
  $("totalWickets").textContent = data.total_wickets;
  $("chartOut").innerHTML = `<img src="${data.chart}" alt="XI Chart">`;
}

function openPopup(p, cb) {
  pending = p;
  onSaved = cb;
  $("modalTitle").textContent = `${p.name} (${p.role})`;
  $("modalApiInfo").textContent = `Country: ${p.country || "N/A"} | Bat: ${p.battingStyle || "N/A"} | Bowl: ${p.bowlingStyle || "N/A"}`;
  $("modalHint").textContent = p.role === "Bowler" ? "Enter wickets & runs" : "Enter runs & wickets";
  $("mRuns").value = p.runs ?? 0;
  $("mWkts").value = p.wickets ?? 0;
  $("statModal").showModal();
}

function handleCardClick(p) {
  const finish = () => {
    const idx = pickedIds.indexOf(p.id);
    if (idx > -1) {
      pickedIds.splice(idx, 1);
    } else if (pickedIds.length >= 11) {
      alert("Already 11/11 selected.");
    } else {
      pickedIds.push(p.id);
    }
    renderGrid();
    showPlayerGraph(p);
    if (pickedIds.length === 11) runFullAnalysis();
  };

  if (p.runs === null || p.wickets === null) openPopup(p, finish);
  else finish();
}

function removePlayerFromSquad(playerId) {
  players = players.filter((item) => item.id !== playerId);
  pickedIds = pickedIds.filter((id) => id !== playerId);
  renderGrid();
  if (pickedIds.length === 11) runFullAnalysis();
}

function renderGrid() {
  $("squadGrid").innerHTML = "";
  players.forEach((p) => {
    const card = document.createElement("div");
    card.className = pickedIds.includes(p.id) ? "card picked" : "card";
    card.innerHTML = `
      <div class="pic-wrap">
        <img class="pic" src="${p.img || DEFAULT_ICON}" alt="${p.name}">
        <label class="cam" title="Upload icon">+<input type="file" accept="image/*" hidden></label>
      </div>
      <div class="pname">${p.name}</div>
      <div class="psub">${p.team} • ${p.role}</div>
      <div class="pstat">R: ${p.runs ?? "?"} | W: ${p.wickets ?? "?"}</div>
    `;
    card.onclick = () => handleCardClick(p);
    card.querySelector(".cam").onclick = (e) => e.stopPropagation();
    card.querySelector("input").onchange = async (e) => {
      if (!e.target.files.length) return;
      const fd = new FormData();
      fd.append("icon", e.target.files[0]);
      const up = await (await fetch("/api/upload-icon", { method: "POST", body: fd })).json();
      if (up.url) p.img = up.url;
      renderGrid();
    };

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "del-btn";
    delBtn.title = "Remove player";
    delBtn.textContent = "×";
    delBtn.onclick = (e) => {
      e.stopPropagation();
      removePlayerFromSquad(p.id);
    };
    card.appendChild(delBtn);

    $("squadGrid").appendChild(card);
  });

  const c = $("xiCounter");
  c.textContent = pickedIds.length === 11 ? "11 / 11 (Ready)" : `${pickedIds.length} / 11`;
  c.classList.toggle("ready", pickedIds.length === 11);
}

$("pTeamSelect").onchange = () => {
  const custom = $("pTeamSelect").value === "CUSTOM";
  $("pCustomTeam").hidden = !custom;
  $("pCustomTeam").required = custom;
};

$("addPlayerForm").onsubmit = async (e) => {
  e.preventDefault();
  const rawName = $("pName").value.trim();
  const team = ($("pTeamSelect").value === "CUSTOM" ? $("pCustomTeam").value : $("pTeamSelect").value).trim().toUpperCase();
  const info = await (await fetch(`/api/player-info?name=${encodeURIComponent(rawName)}`)).json();

  let img = (info.img && info.img.startsWith("http")) ? info.img : DEFAULT_ICON;
  if ($("pIcon").files[0]) {
    const fd = new FormData();
    fd.append("icon", $("pIcon").files[0]);
    const up = await (await fetch("/api/upload-icon", { method: "POST", body: fd })).json();
    if (up.url) img = up.url;
  }

  const p = {
    id: `p_${Date.now()}`,
    name: (info.found && info.name) ? info.name : rawName,
    team,
    role: (info.found && info.role) ? info.role : $("pRole").value,
    country: info.country || "",
    battingStyle: info.battingStyle || "",
    bowlingStyle: info.bowlingStyle || "",
    runs: null,
    wickets: null,
    img,
    custom: true
  };
  players.unshift(p);
  $("addPlayerForm").reset();
  $("pCustomTeam").hidden = true;
  renderGrid();
  handleCardClick(p);
};

$("statModalForm").onsubmit = (e) => {
  e.preventDefault();
  if (!pending) return;
  pending.runs = parseInt($("mRuns").value, 10) || 0;
  pending.wickets = parseInt($("mWkts").value, 10) || 0;
  $("statModal").close();
  const cb = onSaved;
  pending = onSaved = null;
  if (cb) cb();
};

$("modalCancel").onclick = () => {
  $("statModal").close();
  pending = onSaved = null;
};

$("matchSelect").onchange = async (e) => {
  updateLiveAndTeams();
  if (!e.target.value) return;
  const squad = await (await fetch(`/api/squad/${e.target.value}`)).json();
  players = [...players.filter((p) => p.custom), ...squad];
  renderGrid();
};

$("refreshLiveBtn").onclick = async () => {
  const cur = $("matchSelect").value;
  await loadMatches();
  if (cur) $("matchSelect").value = cur;
  updateLiveAndTeams();
};

$("runBtn").onclick = runFullAnalysis;
$("metricSelect").onchange = runFullAnalysis;

loadMatches();

async function drawExtraGraph() {
  const xi = players.filter((p) => pickedIds.includes(p.id));
  if (!xi.length) {
    alert("Pick at least 1 player first.");
    return;
  }
  const res = await fetch("/api/extra-graph", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      xi,
      metric: $("extraMetricSelect").value,
      graph_type: $("extraTypeSelect").value
    })
  });
  const data = await res.json();
  if (data.chart) {
    $("extraChartOut").innerHTML = `<img src="${data.chart}" alt="${data.label}">`;
  }
}

if ($("extraPlotBtn")) $("extraPlotBtn").addEventListener("click", drawExtraGraph);
if ($("extraTypeSelect")) $("extraTypeSelect").addEventListener("change", drawExtraGraph);
if ($("extraMetricSelect")) $("extraMetricSelect").addEventListener("change", drawExtraGraph);