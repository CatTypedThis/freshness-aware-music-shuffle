// Player-first frontend for the freshness-aware shuffle prototype.
// Algorithm selection arms the NEXT Shuffle; the active queue keeps its mode.

const audio = document.getElementById("audio");
let encounterActive = false;
let lastCheckpointAt = 0;
let blindedMode = false;
let knownAlgorithms = [];
// Local mirror of the server's countable-time accumulator for the current
// encounter, so the listening-progress meter can render live without a
// round-trip. It only advances on continuous forward playback (not on
// seeks/pauses), matching the server's countable-playback semantics.
let localCountableSeconds = 0;
let lastTickPosition = 0;

// --- Helpers ---
const fmt = (s) => {
  if (!s || s < 0) s = 0;
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
};

// Listened threshold matches the listening contract: half the track duration,
// clamped to a 30s minimum and 4-minute maximum. exposure >= threshold flips
// the track from 'exposed' to 'listened'.
const LISTEN_MIN = 30;
const LISTEN_MAX = 240;
const listenedThreshold = (duration) => Math.max(LISTEN_MIN, Math.min(LISTEN_MAX, (duration || 0) / 2));

// Update the listening-progress meter: fill = countable time so far (relative
// to the threshold), tick = where the threshold sits on the track's timeline.
function updateExposureBar(duration, countableSeconds) {
  const meter = document.getElementById("exposure-meter");
  const fill = document.getElementById("exposure-fill");
  const tick = document.getElementById("exposure-threshold");
  const statusEl = document.getElementById("exposure-status");
  const countEl = document.getElementById("exposure-count");
  const goalEl = document.getElementById("exposure-goal");
  if (!meter || !duration || duration <= 0) return;
  const threshold = listenedThreshold(duration);
  const fillPct = Math.min(100, (countableSeconds / threshold) * 100);
  const tickPct = Math.min(100, (threshold / duration) * 100);
  fill.style.width = fillPct + "%";
  tick.style.left = tickPct + "%";
  const reached = countableSeconds >= threshold;
  fill.classList.toggle("listened", reached);
  statusEl.classList.toggle("listened", reached);
  statusEl.textContent = reached ? "listened ✓" : "exposed";
  countEl.textContent = `${Math.round(countableSeconds)}s countable`;
  goalEl.textContent = reached
    ? `threshold was ${Math.round(threshold)}s`
    : `listened at ${Math.round(threshold)}s`;
}

async function api(path, method = "GET", body = null) {
  const opts = { method, headers: {} };
  if (body) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

// Render a queue row with a freshness badge so the algorithm's coverage
// behavior is visible: unheard (open claim), heard (last played), exposed,
// or listened.
function freshnessBadge(t) {
  let badgeClass = "freshness ";
  let badgeText = "";
  let title = "";
  if (t.freshness === "unheard") {
    badgeClass += "unheard";
    badgeText = "unheard";
    title = "Never played — has an open coverage claim";
  } else if (t.freshness === "exposed") {
    badgeClass += "exposed";
    badgeText = `${t.exposure_seconds}s`;
    title = `Partially heard (${t.exposure_seconds}s exposed), not yet listened`;
  } else if (t.freshness === "heard") {
    badgeClass += "heard";
    const ago = t.last_listen_wall ? relativeTime(t.last_listen_wall) : "?";
    badgeText = ago;
    title = `Last played ${ago}`;
  } else {
    badgeClass += "listened";
    badgeText = "listened";
    title = "Fully listened — coverage satisfied";
  }
  const prefMark = t.preference !== "neutral" ? `<span class="pref-mark ${t.preference}">${prefLabel(t.preference)}</span>` : "";
  return `
    <li class="${t.current ? "current" : ""} ${t.reached ? "reached" : ""}" data-index="${t.index}">
      <span class="idx">${t.index + 1}</span>
      <span class="t-title">${escapeHtml(t.title)}</span>
      <span class="freshness-badge ${badgeClass}" title="${title}">${badgeText}</span>
      <span class="t-artist">${escapeHtml(t.artist)}</span>
      ${prefMark}
      <span class="t-dur">${fmt(t.duration)}</span>
      <div class="t-actions">
        <button data-act="goto">Play</button>
      </div>
    </li>`;
}

function prefLabel(p) {
  return { less: "↓", liked: "♥", favorite: "★" }[p] || "";
}

function relativeTime(iso) {
  if (!iso) return "?";
  const then = new Date(iso).getTime();
  const days = (Date.now() - then) / 86400000;
  if (days < 1) return "today";
  if (days < 2) return "1d";
  if (days < 30) return `${Math.floor(days)}d`;
  if (days < 365) return `${Math.floor(days / 30)}mo`;
  return `${Math.floor(days / 365)}y`;
}

function setStatus(text) {
  document.getElementById("status").textContent = text;
}

// --- Navigation ---
document.querySelectorAll("#nav button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#nav button").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`view-${btn.dataset.view}`).classList.add("active");
    if (btn.dataset.view === "history") loadHistory();
    if (btn.dataset.view === "pools") loadPools();
    if (btn.dataset.view === "library") loadLibrary();
    if (btn.dataset.view === "queue") loadQueue();
    if (btn.dataset.view === "study" && window.loadStudy) window.loadStudy();
  });
});

// --- State bootstrap ---
async function refreshState() {
  const state = await api("/api/state");
  document.getElementById("event-count").textContent = state.event_count;
  blindedMode = state.blinded;
  document.getElementById("blinded").checked = state.blinded;
  if (state.scanned) {
    setStatus(`${state.track_count} tracks indexed`);
    document.getElementById("library-meta").textContent =
      `${state.track_count} tracks · ${state.skipped_count} skipped · ${state.duplicate_count} duplicates`;
  } else {
    setStatus("Library not scanned");
  }
  // Algorithm selector. Preserve the user's selection across rebuilds —
  // rewriting innerHTML resets the dropdown to the first option (Candidate B),
  // which made it look as if the chosen algorithm had reverted.
  const sel = document.getElementById("armed-algorithm");
  knownAlgorithms = state.algorithms;
  const prev = sel.value;  // remember before rebuild
  sel.innerHTML = state.algorithms
    .map((a) => `<option value="${a.id}">${a.label}</option>`)
    .join("");
  sel.value = knownAlgorithms.some((a) => a.id === prev) ? prev : state.armed_algorithm_id || "candidate_b";
  // The Study view locks the selector and the pool while a scored session runs.
  if (window.studyHooks) window.studyHooks.onPlayerStateChanged();
}

// --- Now Playing ---
async function loadNowPlaying() {
  const data = await api("/api/queue");
  const np = data.now_playing;
  const titleEl = document.getElementById("np-title");
  const artEl = document.getElementById("np-artwork");
  if (!np) {
    titleEl.textContent = "Nothing playing";
    document.getElementById("np-artist").textContent = "";
    document.getElementById("np-album").textContent = "";
    document.getElementById("np-active-mode").textContent = "—";
    document.getElementById("np-armed-mode").textContent = "Next: —";
    artEl.innerHTML = '<span class="artwork-placeholder">♪</span>';
    return;
  }
  titleEl.textContent = np.title;
  document.getElementById("np-artist").textContent = np.artist || "—";
  document.getElementById("np-album").textContent = np.album || "";
  document.getElementById("np-active-mode").textContent = np.active_algorithm || "—";
  document.getElementById("np-armed-mode").textContent = `Next: ${np.armed_algorithm}`;
  document.getElementById("np-duration").textContent = fmt(np.duration);

  if (np.track_id && np.has_artwork !== false) {
    artEl.innerHTML = `<img src="/api/artwork/${np.track_id}" alt="" />`;
  } else {
    artEl.innerHTML = '<span class="artwork-placeholder">♪</span>';
  }

  // Highlight the current preference button.
  document.querySelectorAll("#pref-buttons button").forEach((b) => {
    b.classList.toggle("active", b.dataset.pref === np.preference);
  });

  // Load audio only if the src changed (avoids restarting on refresh).
  const expected = `/api/audio/${np.track_id}`;
  if (!audio.src.endsWith(expected)) {
    audio.src = expected;
    audio.load();
  }

  // Reset the listening-progress meter for this track.
  localCountableSeconds = 0;
  lastTickPosition = 0;
  updateExposureBar(np.duration, 0);
}

// --- Playback encounter journaling ---
audio.addEventListener("play", async () => {
  if (encounterActive) {
    await api("/api/encounter/state", "POST", { kind: "resume" });
    return;
  }
  const np = await api("/api/queue");
  if (!np.now_playing) return;
  await api("/api/encounter/start", "POST", { source: "queue" });
  encounterActive = true;
  lastCheckpointAt = audio.currentTime;
  lastTickPosition = audio.currentTime;
  localCountableSeconds = 0;
  setStatus("Playing");
});

audio.addEventListener("pause", async () => {
  if (!encounterActive) return;
  // Only a user/seek pause reaches here; natural end fires 'ended'.
  if (!audio.ended) {
    await api("/api/encounter/state", "POST", { kind: "pause" });
    setStatus("Paused");
  }
});

audio.addEventListener("seeking", async () => {
  if (!encounterActive) return;
  // Bank the real playback up to the pre-seek position, before it jumps.
  await api("/api/encounter/checkpoint", "POST", {
    position: audio.currentTime, playing: !audio.paused,
  });
});

audio.addEventListener("seeked", async () => {
  // The position just jumped. Flag this checkpoint as a seek so the server
  // banks zero countable time for the jump (glossary: seeking contributes no
  // audible time), then resume normal tracking from the new position.
  if (encounterActive) {
    await api("/api/encounter/checkpoint", "POST", {
      position: audio.currentTime, playing: !audio.paused, seeked: true,
    });
  }
  lastCheckpointAt = audio.currentTime;
  // Seeks bank zero countable time; re-anchor the local accumulator here.
  lastTickPosition = audio.currentTime;
});

audio.addEventListener("timeupdate", async () => {
  document.getElementById("np-current").textContent = fmt(audio.currentTime);
  // Advance the local countable accumulator by real forward playback only.
  // timeupdate fires ~4x/sec during continuous play; a jump >2s between
  // ticks indicates a seek (handled above) and is not counted.
  if (encounterActive && !audio.paused) {
    const delta = audio.currentTime - lastTickPosition;
    if (delta > 0 && delta < 2) {
      localCountableSeconds += delta;
    }
    lastTickPosition = audio.currentTime;
    updateExposureBar(audio.duration || 0, localCountableSeconds);
  }
  // Checkpoint roughly every 15 seconds of playback (contract 13).
  if (encounterActive && Math.abs(audio.currentTime - lastCheckpointAt) >= 15) {
    await api("/api/encounter/checkpoint", "POST", {
      position: audio.currentTime, playing: !audio.paused,
    });
    lastCheckpointAt = audio.currentTime;
  }
});

audio.addEventListener("ended", async () => {
  if (!encounterActive) return;
  // Bank the final interval up to the natural end position.
  await api("/api/encounter/end", "POST", {
    reason: "natural_completion", natural_end: true, position: audio.duration || audio.currentTime,
  });
  encounterActive = false;
  setStatus("Track ended");
  await api("/api/queue/next", "POST", {});
  await loadNowPlaying();
  // Auto-advance continues the queue.
  if (audio.src) {
    audio.play().catch(() => {});
  }
});

// --- Transport controls (skip / previous / play-pause) ---
// End the current encounter with the real stop position so the final partial
// interval (since the last ~15s checkpoint) is banked, not lost. Every path
// that leaves a track or a queue goes through here, so no playback attempt is
// left without an end event (ticket 16).
async function endActiveEncounter(reason) {
  if (!encounterActive) return;
  await api("/api/encounter/end", "POST", {
    reason: reason || "manual_change", natural_end: false, position: audio.currentTime,
  });
  encounterActive = false;
}

async function changeTrack(endpoint, reason) {
  await endActiveEncounter(reason);
  await api(endpoint, "POST", {});
  await loadNowPlaying();
  if (audio.src) {
    audio.play().catch(() => {});
  }
}

document.getElementById("btn-skip").addEventListener("click", () => changeTrack("/api/queue/skip", "brief_skip"));
document.getElementById("btn-prev").addEventListener("click", () => changeTrack("/api/queue/previous", "manual_change"));

document.getElementById("btn-play").addEventListener("click", () => {
  if (audio.paused) {
    audio.play().catch(() => {});
  } else {
    audio.pause();
  }
});

// Keep the play button glyph in sync with audio state.
audio.addEventListener("play", () => {
  document.getElementById("btn-play").textContent = "⏸";
});
audio.addEventListener("pause", () => {
  document.getElementById("btn-play").textContent = "▶";
});

// --- Preference buttons ---
document.querySelectorAll("#pref-buttons button").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const np = await api("/api/queue");
    if (!np.now_playing) return;
    await api("/api/preference", "POST", {
      track_id: np.now_playing.track_id,
      preference: btn.dataset.pref,
    });
    document.querySelectorAll("#pref-buttons button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
  });
});

// --- Inspector controls ---
document.getElementById("armed-algorithm").addEventListener("change", async (e) => {
  await api("/api/arm", "POST", { algorithm: e.target.value });
  await loadNowPlaying();
});

document.getElementById("blinded").addEventListener("change", async (e) => {
  await api("/api/blinded", "POST", { blinded: e.target.checked });
  await refreshState();
  await loadNowPlaying();
});

document.getElementById("btn-shuffle").addEventListener("click", async () => {
  // Playback open on the outgoing queue ends first with its real position.
  await endActiveEncounter("queue_replacement");
  const poolSel = document.getElementById("pool-select");
  if (window.studyHooks && window.studyHooks.isActive()) {
    // Inside a scored session the study owns the queue behavior and the pool,
    // so this is an early reshuffle that the study logs as part of the session.
    await api("/api/shuffle", "POST", {});
    setStatus("Queue reshuffled (logged by the study)");
  } else {
    if (!poolSel.value) {
      // No pool yet: create one from the full library.
      const { pool_id } = await api("/api/pool", "POST", { name: "Full Library" });
      await loadPools();
      poolSel.value = pool_id;
    }
    await api("/api/shuffle", "POST", { pool_id: poolSel.value });
    setStatus("New queue generated");
  }
  await loadQueue();
  await loadNowPlaying();
  await refreshState();
});

document.getElementById("btn-pool-from-library").addEventListener("click", async () => {
  const name = prompt("Pool name:", "Full Library");
  if (!name) return;
  await api("/api/pool", "POST", { name });
  await loadPools();
});

document.getElementById("btn-journal").addEventListener("click", async () => {
  const data = await api("/api/journal/events");
  const pre = document.getElementById("journal-pre");
  pre.textContent = data.events
    .map((e) => `[${e.sequence_number}] ${e.occurred_at_utc} ${e.event_type}` +
      (e.track_id ? ` track=${e.track_id}` : "") +
      (e.payload ? ` ${JSON.stringify(e.payload).slice(0, 120)}` : ""))
    .join("\n");
  document.getElementById("journal-dialog").showModal();
});

// --- Queue view ---
async function loadQueue() {
  const data = await api("/api/queue");
  const list = document.getElementById("queue-list");
  const meta = document.getElementById("queue-meta");
  list.innerHTML = "";
  if (!data.queue.length) {
    meta.textContent = "No active queue";
    return;
  }
  const reached = data.queue.filter((t) => t.reached).length;
  const unheard = data.queue.filter((t) => t.freshness === "unheard").length;
  meta.textContent = `${data.queue.length} tracks · ${reached} reached · ${unheard} unheard`;
  list.innerHTML = data.queue
    .map((t) => freshnessBadge(t))
    .join("");
  list.querySelectorAll("li").forEach((li) => {
    li.addEventListener("click", async (e) => {
      if (e.target.tagName === "BUTTON") return;
      // Jumping within the queue ends the open playback attempt with its real position.
      await endActiveEncounter("manual_change");
      await api("/api/queue/goto", "POST", { index: parseInt(li.dataset.index) });
      await loadNowPlaying();
      audio.play().catch(() => {});
    });
  });
}

// --- History view ---
async function loadHistory() {
  const data = await api("/api/history");
  const list = document.getElementById("history-list");
  list.innerHTML = "";
  if (!data.history.length) {
    list.innerHTML = '<li class="hint">No listening history yet. Play a track to begin.</li>';
    return;
  }
  list.innerHTML = data.history
    .map((h) => {
      const badge = h.is_listened
        ? '<span class="badge listened">listened</span>'
        : `<span class="badge exposed">${h.accumulated_exposure}s exposed</span>`;
      return `
        <li>
          <span class="t-title">${escapeHtml(h.title)} ${badge}</span>
          <span class="t-artist">${escapeHtml(h.artist)}</span>
          <span class="t-dur">${h.last_listen_wall ? new Date(h.last_listen_wall).toLocaleString() : ""}</span>
        </li>`;
    })
    .join("");
}

// --- Pools view ---
async function loadPools() {
  const data = await api("/api/pools");
  const list = document.getElementById("pool-list");
  const sel = document.getElementById("pool-select");
  list.innerHTML = "";
  sel.innerHTML = data.pools
    .map((p) => `<option value="${p.pool_id}">${p.name} (${p.track_count})</option>`)
    .join("");
  if (!data.pools.length) {
    list.innerHTML = '<li class="hint">No pools yet. Use the testing controls to create one.</li>';
    return;
  }
  list.innerHTML = data.pools
    .map((p) => `
      <li>
        <span class="p-name">${escapeHtml(p.name)}</span>
        <span class="p-count">${p.track_count} tracks</span>
        <button data-pool="${p.pool_id}">Shuffle this</button>
      </li>`)
    .join("");
  list.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (window.studyHooks && window.studyHooks.isActive()) {
        setStatus("Pool shuffles are paused during a scored session");
        return;
      }
      await endActiveEncounter("queue_replacement");
      await api("/api/arm", "POST", { algorithm: document.getElementById("armed-algorithm").value });
      await api("/api/shuffle", "POST", { pool_id: btn.dataset.pool });
      await loadQueue();
      await loadNowPlaying();
    });
  });
}

// --- Library view ---
async function loadLibrary() {
  const search = document.getElementById("library-search").value;
  const data = await api(`/api/tracks?limit=300${search ? `&search=${encodeURIComponent(search)}` : ""}`);
  const list = document.getElementById("library-list");
  list.innerHTML = data.tracks
    .map((t) => `
      <li data-track="${t.track_id}">
        <span class="t-title">${escapeHtml(t.title)}</span>
        <span class="t-artist">${escapeHtml(t.artist)}</span>
        <span class="t-dur">${fmt(t.duration)}</span>
      </li>`)
    .join("");
  list.querySelectorAll("li").forEach((li) => {
    li.addEventListener("click", async () => {
      // Add to queue if a session is active, otherwise just inform.
      if (!audio.src) {
        setStatus("Press Shuffle to start a queue first");
        return;
      }
      await api("/api/queue/play_next", "POST", { track_id: li.dataset.track });
      setStatus("Added to queue");
    });
  });
}

document.getElementById("library-search").addEventListener("input", () => loadLibrary());

document.getElementById("btn-scan").addEventListener("click", async () => {
  setStatus("Scanning library…");
  document.getElementById("btn-scan").disabled = true;
  try {
    const result = await api("/api/scan", "POST");
    setStatus(`Scanned ${result.track_count} tracks`);
    await refreshState();
  } catch (e) {
    setStatus("Scan failed: " + e.message);
  }
  document.getElementById("btn-scan").disabled = false;
});

function escapeHtml(s) {
  if (!s) return "";
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

// --- Init ---
(async () => {
  await refreshState();
  await loadNowPlaying();
  await loadQueue();
})();
