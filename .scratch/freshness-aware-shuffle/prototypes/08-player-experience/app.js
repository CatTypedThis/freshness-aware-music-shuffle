/*
 * PROTOTYPE ONLY.
 * Three player-experience variants, switchable with ?variant=A|B|C.
 * All state is synthetic and in memory; this code must not become production code.
 */

const variants = {
  A: "Player first",
  B: "Queue command center",
  C: "Listening focus",
};

const algorithms = [
  { code: "Mode A", name: "Fresh uniform" },
  { code: "Mode B", name: "Candidate A" },
  { code: "Mode C", name: "Candidate B" },
  { code: "Mode D", name: "Weights-only" },
  { code: "Mode E", name: "Oldest-first" },
];

const tracks = [
  { title: "Vertigo Flowers", artist: "Nothing", album: "Tired of Tomorrow", length: "3:25", fresh: "Open claim" },
  { title: "Midnight City", artist: "M83", album: "Hurry Up, We're Dreaming", length: "4:03", fresh: "6 months" },
  { title: "Heavy Water / I'd Rather Be Sleeping", artist: "Grouper", album: "Dragging a Dead Deer Up a Hill", length: "2:53", fresh: "Open claim" },
  { title: "Rosemary", artist: "Deftones", album: "Koi No Yokan", length: "6:53", fresh: "2 years" },
  { title: "Sugar for the Pill", artist: "Slowdive", album: "Slowdive", length: "4:30", fresh: "Open claim" },
  { title: "Dissolved Girl", artist: "Massive Attack", album: "Mezzanine", length: "6:07", fresh: "11 months" },
  { title: "Falling Ashes", artist: "Slowdive", album: "Slowdive", length: "8:00", fresh: "4 months" },
  { title: "Lorelei", artist: "Cocteau Twins", album: "Treasure", length: "3:43", fresh: "Open claim" },
];

const listeningHistory = [
  ["Souvlaki Space Station", "Slowdive", "Listened · 9 min ago"],
  ["The Rip", "Portishead", "Meaningfully exposed · 16 min ago"],
  ["Cherry-coloured Funk", "Cocteau Twins", "Brief skip · 22 min ago"],
];

const state = {
  variant: readVariant(),
  activeAlgorithm: "Mode C",
  selectedAlgorithm: "Mode C",
  pendingChoice: false,
  revealed: false,
  pool: "All music",
  queueRevision: 184,
  currentIndex: 0,
  playing: true,
  preference: "Neutral",
  activeTab: "Queue",
  toast: "",
};

function readVariant() {
  const value = new URLSearchParams(location.search).get("variant")?.toUpperCase();
  return variants[value] ? value : "A";
}

function algorithmLabel(code) {
  const item = algorithms.find((algorithm) => algorithm.code === code);
  return state.revealed ? `${item.code} · ${item.name}` : item.code;
}

function setVariant(next) {
  state.variant = next;
  const url = new URL(location.href);
  url.searchParams.set("variant", next);
  window.history.replaceState({}, "", url);
  render();
}

function cycleVariant(direction) {
  const keys = Object.keys(variants);
  const current = keys.indexOf(state.variant);
  setVariant(keys[(current + direction + keys.length) % keys.length]);
}

function toast(message) {
  state.toast = message;
  render();
  window.clearTimeout(toast.timer);
  toast.timer = window.setTimeout(() => {
    state.toast = "";
    render();
  }, 2400);
}

function rebuildQueue(message) {
  state.activeAlgorithm = state.selectedAlgorithm;
  state.queueRevision += 1;
  state.currentIndex = 0;
  state.pendingChoice = false;
  toast(message || `New queue Q-${state.queueRevision} created with ${algorithmLabel(state.activeAlgorithm)}.`);
}

function chooseAlgorithm(code) {
  state.selectedAlgorithm = code;

  if (state.variant === "A") {
    state.pendingChoice = false;
    toast(`${algorithmLabel(code)} is armed. The active queue stays stable until Shuffle.`);
  } else if (state.variant === "B") {
    state.pendingChoice = code !== state.activeAlgorithm;
    render();
  } else {
    rebuildQueue(`${algorithmLabel(code)} selected; the active queue was immediately replaced.`);
  }
}

function keepQueue() {
  state.pendingChoice = false;
  toast(`Q-${state.queueRevision} stays on ${algorithmLabel(state.activeAlgorithm)}; ${algorithmLabel(state.selectedAlgorithm)} is armed for Shuffle.`);
}

function cycleAlgorithm() {
  const current = algorithms.findIndex((item) => item.code === state.selectedAlgorithm);
  chooseAlgorithm(algorithms[(current + 1) % algorithms.length].code);
}

function selectTrack(index) {
  state.currentIndex = index;
  state.playing = true;
  state.preference = "Neutral";
  toast(`Playing ${tracks[index].title}. This is a stub; no listening history was changed.`);
}

function topbar(extra = "") {
  return `
    <header class="topbar">
      <div class="brand">Drift</div>
      <span class="prototype-tag">Prototype</span>
      ${extra}
      <div class="spacer"></div>
      <span class="muted tiny">${state.pool} · 2,429 tracks</span>
      <button class="ghost" data-action="reveal">${state.revealed ? "Hide labels" : "Reveal labels"}</button>
    </header>`;
}

function artwork() {
  return `<div class="artwork" aria-label="Synthetic album artwork"><div class="artwork-mark">◒</div></div>`;
}

function transport() {
  return `
    <div class="transport" aria-label="Playback controls">
      <button data-action="previous" aria-label="Previous track">↶</button>
      <button class="play" data-action="play" aria-label="${state.playing ? "Pause" : "Play"}">${state.playing ? "Ⅱ" : "▶"}</button>
      <button data-action="next" aria-label="Next track">↷</button>
    </div>`;
}

function preference() {
  return `
    <div class="preference" aria-label="Explicit shuffle preference">
      ${["Less Often", "Neutral", "Liked", "Favorite"].map((value) => `
        <button class="${state.preference === value ? "active" : ""}" data-preference="${value}">${value}</button>
      `).join("")}
    </div>`;
}

function modes() {
  return `
    <div class="segmented" aria-label="Test algorithm">
      ${algorithms.map((item) => `
        <button class="${state.selectedAlgorithm === item.code ? "active" : ""}" data-algorithm="${item.code}" title="${state.revealed ? item.name : "Blinded test mode"}">${state.revealed ? item.name.replace("Candidate ", "Candidate ") : item.code.replace("Mode ", "")}</button>
      `).join("")}
    </div>`;
}

function queueRows(limit = tracks.length, table = false) {
  return tracks.slice(0, limit).map((track, index) => `
    <button class="queue-row ${state.currentIndex === index ? "active" : ""}" data-track="${index}">
      <span class="number">${state.currentIndex === index ? "▶" : index + 18}</span>
      <span class="queue-main"><strong>${track.title}</strong><small>${track.artist}</small></span>
      ${table ? `<span class="album muted tiny">${track.album}</span>` : ""}
      <span class="freshness ${track.fresh === "Open claim" ? "open" : ""}">${track.fresh}</span>
    </button>
  `).join("");
}

function historyRows() {
  return `<div class="history-list">${listeningHistory.map((item) => `
    <div class="history-item"><span><strong>${item[0]}</strong><br><small>${item[1]}</small></span><small>${item[2]}</small></div>
  `).join("")}</div>`;
}

function stateStrip() {
  const cells = [
    ["Active queue", algorithmLabel(state.activeAlgorithm)],
    ["Next shuffle", algorithmLabel(state.selectedAlgorithm)],
    ["Queue", `Q-${state.queueRevision} · stable`],
    ["Pool snapshot", state.pool],
    ["Position", `${state.currentIndex + 18} / 2,429`],
    ["Preference", state.preference],
  ];
  return `<aside class="state-strip" aria-label="Visible prototype state">${cells.map(([label, value]) => `<div class="state-cell"><small>${label}</small><strong>${value}</strong></div>`).join("")}</aside>`;
}

function switcher() {
  return `
    <nav class="switcher" aria-label="Prototype variant switcher" data-prototype-only="true">
      <button data-action="variant-prev" aria-label="Previous variant">←</button>
      <div class="switcher-label">${state.variant} — ${variants[state.variant]}</div>
      <button data-action="variant-next" aria-label="Next variant">→</button>
    </nav>`;
}

function variantA() {
  const track = tracks[state.currentIndex];
  return `
    ${topbar('<span class="muted tiny">Player workspace</span>')}
    <main class="a-grid">
      <nav class="a-sidebar" aria-label="Library navigation">
        <div class="nav-label">Listen</div>
        <button class="nav-item active">▶ <span>Now playing</span></button>
        <button class="nav-item">≡ <span>Queue</span></button>
        <button class="nav-item">↺ <span>History</span></button>
        <div class="nav-label">Shuffle pools</div>
        <button class="nav-item active">♫ <span>All music</span></button>
        <button class="nav-item">★ <span>Favorites</span></button>
        <button class="nav-item">＋ <span>New pool</span></button>
      </nav>

      <section class="a-main">
        <article class="a-player">
          ${artwork()}
          <div class="player-meta">
            <div><div class="eyebrow">Playing from ${state.pool}</div><h1 class="track-title">${track.title}</h1><p class="artist">${track.artist} · ${track.album}</p></div>
            <div class="progress"><span></span></div>
            ${transport()}
            <div><div class="muted tiny" style="margin-bottom:8px">Shuffle preference · explicit, never inferred</div>${preference()}</div>
          </div>
        </article>
        <article class="panel a-queue">
          <div class="panel-title"><h2>Up next</h2><span class="muted tiny">Stable queue · ${2_429 - state.currentIndex - 1} remaining</span></div>
          <div class="queue-list">${queueRows(6)}</div>
        </article>
      </section>

      <aside class="a-inspector">
        <section class="inspector-block">
          <div><span class="eyebrow">Test mode</span><h3 style="margin-top:5px">Next Shuffle</h3></div>
          ${modes()}
          <div class="callout">Active queue: <strong>${algorithmLabel(state.activeAlgorithm)}</strong><br>Selected: <strong>${algorithmLabel(state.selectedAlgorithm)}</strong>. A mode change waits for the next explicit Shuffle, so Q-${state.queueRevision} never moves underneath you.</div>
          <button class="primary" data-action="shuffle">Shuffle ${state.pool}</button>
        </section>
        <section class="inspector-block">
          <div><span class="eyebrow">Queue context</span><h3 style="margin-top:5px">Why this feels fresh</h3></div>
          <p class="muted tiny" style="line-height:1.55">19 of the next 30 tracks have open coverage claims. Tracks you merely queued before are not marked listened.</p>
          <button class="ghost" data-action="tab-history">View listening history</button>
        </section>
      </aside>
    </main>`;
}

function variantB() {
  const track = tracks[state.currentIndex];
  return `
    ${topbar('<span class="muted tiny">Queue workspace</span>')}
    <main class="b-shell">
      <section class="command-bar">
        <div class="command-title"><h1>All music queue</h1><p>Q-${state.queueRevision} · ${2_429 - state.currentIndex - 1} tracks remaining · pool snapshot retained</p></div>
        ${modes()}
        <button class="primary blue" data-action="shuffle">Shuffle</button>
      </section>
      <section class="b-workspace">
        <article class="panel b-queue">
          <div class="table-head"><span>#</span><span>Track</span><span>Album</span><span>Freshness</span></div>
          <div class="queue-list">${queueRows(8, true)}</div>
        </article>
        <aside class="b-side">
          ${state.pendingChoice ? `
            <section class="panel b-card choice-card">
              <div><span class="eyebrow" style="color:var(--warning)">Mode changed</span><h3 style="margin-top:5px">What happens to Q-${state.queueRevision}?</h3></div>
              <p class="muted tiny" style="line-height:1.5">${algorithmLabel(state.selectedAlgorithm)} needs a new order. Keeping the queue preserves playback; replacing it is an explicit Shuffle.</p>
              <div class="choice-actions"><button class="ghost" data-action="keep-queue">Keep queue</button><button class="primary" data-action="replace-now">Replace now</button></div>
            </section>` : ""}
          <section class="panel b-card">
            <div class="b-now">${artwork()}<div><span class="eyebrow">Now playing</span><h3 style="margin-top:5px">${track.title}</h3><p class="muted tiny" style="margin-top:4px">${track.artist}</p></div></div>
            ${preference()}
          </section>
          <section class="panel b-card">
            <div><span class="eyebrow">Queue health</span><h3 style="margin-top:5px">Protected rediscovery</h3></div>
            <p class="muted tiny" style="line-height:1.5">10 open claims in the first 30 · 25 in the first 70 · no hard-recent violations.</p>
          </section>
        </aside>
      </section>
    </main>
    <footer class="b-playerbar">
      <div><strong>${track.title}</strong><div class="muted tiny">${track.artist} · ${track.album}</div></div>
      ${transport()}
      <div class="state-mini">Q-${state.queueRevision} uses ${algorithmLabel(state.activeAlgorithm)}<br>${state.pendingChoice || state.selectedAlgorithm !== state.activeAlgorithm ? `Next: ${algorithmLabel(state.selectedAlgorithm)}` : "No pending mode change"}</div>
    </footer>`;
}

function variantC() {
  const track = tracks[state.currentIndex];
  return `
    ${topbar('<span class="muted tiny">Focus player</span>')}
    <main class="c-stage">
      <section class="c-visual">${artwork()}</section>
      <section class="c-player">
        <div><div class="eyebrow">${state.pool} · ${state.currentIndex + 18} of 2,429</div><h1 class="track-title">${track.title}</h1><p class="artist">${track.artist} · ${track.album}</p></div>
        <div class="progress"><span></span></div>
        ${transport()}
        <div class="c-meta-row">
          <button class="mode-cycle" data-action="cycle-mode" title="One press changes mode and replaces the queue">Test: ${algorithmLabel(state.activeAlgorithm)} ↻</button>
          <button class="ghost" data-action="shuffle">Shuffle again</button>
          <span class="muted tiny">Mode changes replace the queue immediately</span>
        </div>
        ${preference()}
        <section class="panel drawer">
          <div class="tabs">
            ${["Queue", "History", "Pool"].map((tab) => `<button class="tab ${state.activeTab === tab ? "active" : ""}" data-tab="${tab}">${tab}</button>`).join("")}
          </div>
          ${state.activeTab === "Queue" ? `<div class="queue-list">${queueRows(3)}</div>` : ""}
          ${state.activeTab === "History" ? historyRows() : ""}
          ${state.activeTab === "Pool" ? `<div style="padding:18px"><span class="eyebrow">Shuffle pool</span><h3 style="margin-top:6px">All music</h3><p class="muted tiny" style="margin-top:7px;line-height:1.5">2,429 eligible tracks. This queue keeps its pool snapshot until explicitly replaced.</p></div>` : ""}
        </section>
      </section>
    </main>`;
}

function render() {
  const app = document.querySelector("#app");
  app.innerHTML = `
    <div class="shell variant-${state.variant.toLowerCase()}">
      ${state.variant === "A" ? variantA() : state.variant === "B" ? variantB() : variantC()}
      ${stateStrip()}
      ${switcher()}
      ${state.toast ? `<div class="toast" role="status">${state.toast}</div>` : ""}
    </div>`;
  document.title = `PROTOTYPE ${state.variant} — ${variants[state.variant]}`;
}

document.addEventListener("click", (event) => {
  const target = event.target.closest("button");
  if (!target) return;

  if (target.dataset.algorithm) chooseAlgorithm(target.dataset.algorithm);
  if (target.dataset.track) selectTrack(Number(target.dataset.track));
  if (target.dataset.preference) {
    state.preference = target.dataset.preference;
    toast(`${state.preference} is explicit and only affects flexible queue positions.`);
  }
  if (target.dataset.tab) { state.activeTab = target.dataset.tab; render(); }

  const action = target.dataset.action;
  if (action === "variant-prev") cycleVariant(-1);
  if (action === "variant-next") cycleVariant(1);
  if (action === "reveal") { state.revealed = !state.revealed; render(); }
  if (action === "play") { state.playing = !state.playing; render(); }
  if (action === "next") selectTrack((state.currentIndex + 1) % tracks.length);
  if (action === "previous") selectTrack((state.currentIndex - 1 + tracks.length) % tracks.length);
  if (action === "shuffle") rebuildQueue();
  if (action === "replace-now") rebuildQueue();
  if (action === "keep-queue") keepQueue();
  if (action === "cycle-mode") cycleAlgorithm();
  if (action === "tab-history") { state.activeTab = "History"; setVariant("C"); }
});

window.addEventListener("keydown", (event) => {
  const tag = document.activeElement?.tagName;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(tag) || document.activeElement?.isContentEditable) return;
  if (event.key === "ArrowLeft") cycleVariant(-1);
  if (event.key === "ArrowRight") cycleVariant(1);
});

window.addEventListener("popstate", () => {
  state.variant = readVariant();
  render();
});

render();
