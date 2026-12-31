// Headless browser check of the participant screens (ticket 16).
//
// Drives the real Study view in headless Edge through the DevTools protocol
// (Node's built-in WebSocket, no packages), clicking through the whole
// participant flow against an isolated fixture server. After every step
// before a reveal it scans the rendered Study view and the player's mode label
// for any identifier that could unblind a session.
//
// Usage: node study_ui_check.mjs <base-url> <edge-executable>
// Launched by study_ui_check.py, which owns the isolated server.

import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [base, edgePath] = process.argv.slice(2);
if (!base || !edgePath) {
  console.error("usage: node study_ui_check.mjs <base-url> <edge-executable>");
  process.exit(2);
}

const IDENTIFIERS = [
  "candidate_b", "candidate_a", "weights_only", "fresh_uniform", "oldest_first",
  "Candidate", "Weights Only", "Fresh Uniform", "Oldest First",
  "Mode S", "Mode R", "Mode K", "Mode W", "Mode O",
  "cov-random-slots", "weights-only/", "fresh-uniform/",
];

let passed = 0;
const failures = [];
function check(label, ok, detail = "") {
  if (ok) passed += 1; else failures.push(label);
  console.log(`  [${ok ? "ok" : "FAIL"}] ${label}${detail ? `  (${detail})` : ""}`);
}

// --- Launch headless Edge -----------------------------------------------------

async function freePort() {
  return new Promise((resolve, reject) => {
    const srv = createServer();
    srv.listen(0, "127.0.0.1", () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
    srv.on("error", reject);
  });
}

const debugPort = await freePort();
const profile = mkdtempSync(join(tmpdir(), "shuffle-ui-check-"));
const edge = spawn(edgePath, [
  "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--disable-extensions", `--user-data-dir=${profile}`, `--remote-debugging-port=${debugPort}`,
  "about:blank",
], { stdio: "ignore" });

let pageErrors = [];
let cdp = null;

async function shutdown(code) {
  try { if (cdp) cdp.ws.close(); } catch (err) { /* ignore */ }
  edge.kill();
  await new Promise((resolve) => setTimeout(resolve, 400));
  try { rmSync(profile, { recursive: true, force: true }); } catch (err) { /* ignore */ }
  console.log(`\nstudy_ui_check: ${passed} passed, ${failures.length} failed.`);
  for (const item of failures) console.log(`  FAILED: ${item}`);
  process.exit(code);
}

try {
  let version = null;
  for (let attempt = 0; attempt < 100 && !version; attempt++) {
    try {
      const res = await fetch(`http://127.0.0.1:${debugPort}/json/version`);
      if (res.ok) version = await res.json();
    } catch (err) { /* not up yet */ }
    if (!version) await new Promise((resolve) => setTimeout(resolve, 100));
  }
  if (!version) throw new Error("headless Edge did not start");

  const target = await (await fetch(`http://127.0.0.1:${debugPort}/json/new?about:blank`, {
    method: "PUT",
  })).json();

  // --- Minimal CDP client ----------------------------------------------------
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  let nextId = 0;
  const pending = new Map();
  const listeners = [];
  ws.addEventListener("message", (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
    } else {
      for (const listener of [...listeners]) listener(msg);
    }
  });
  cdp = {
    ws,
    send(method, params = {}) {
      const id = ++nextId;
      ws.send(JSON.stringify({ id, method, params }));
      return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
    },
    waitEvent(method, timeout = 20000) {
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error(`timed out waiting for ${method}`)), timeout);
        const listener = (msg) => {
          if (msg.method !== method) return;
          clearTimeout(timer);
          listeners.splice(listeners.indexOf(listener), 1);
          resolve(msg.params);
        };
        listeners.push(listener);
      });
    },
  };
  listeners.push((msg) => {
    if (msg.method === "Runtime.exceptionThrown") {
      pageErrors.push(msg.params.exceptionDetails.exception?.description
        || msg.params.exceptionDetails.text);
    }
  });

  async function evaluate(expression) {
    const res = await cdp.send("Runtime.evaluate", {
      expression, awaitPromise: true, returnByValue: true,
    });
    if (res.exceptionDetails) {
      throw new Error(`page error: ${res.exceptionDetails.exception?.description
        || res.exceptionDetails.text}`);
    }
    return res.result.value;
  }

  // The flow asks for confirmation at the points where a person would pause.
  await cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: "window.confirm = () => true;" });
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");

  // --- Helpers over the page and the API --------------------------------------
  const studyText = () => evaluate('document.getElementById("study-root").innerText');
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  async function waitFor(needle, label = needle, timeout = 20000) {
    const limit = Date.now() + timeout;
    while (Date.now() < limit) {
      if ((await studyText()).includes(needle)) return true;
      await sleep(100);
    }
    check(`page shows: ${label}`, false, `last text: ${(await studyText()).slice(0, 300)}`);
    return false;
  }

  const formSubmit = (kind) => evaluate(`(() => {
    const form = document.querySelector('form[data-form="${kind}"]');
    if (!form) return false; form.requestSubmit(); return true; })()`);

  const clickAct = (act) => evaluate(`(() => {
    const el = [...document.querySelectorAll('#study-root [data-act="${act}"]')][0];
    if (!el) return false; el.click(); return true; })()`);

  const clickActFor = (act, sessionId) => evaluate(`(() => {
    const el = document.querySelector('#study-root [data-act="${act}"][data-session="${sessionId}"]');
    if (!el) return false; el.click(); return true; })()`);

  const clickText = (selector, text) => evaluate(`(() => {
    const el = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((e) => e.textContent.includes(${JSON.stringify(text)}));
    if (!el) return false; el.click(); return true; })()`);

  const setValue = (selector, value) => evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return false; el.value = ${JSON.stringify(value)};
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true })); return true; })()`);

  const pick = (name, value) => evaluate(`(() => {
    const el = document.querySelector('#study-root form input[name="${name}"][value="${value}"]');
    if (!el) return false; el.click(); return true; })()`);

  async function api(path, method = "GET", body) {
    const res = await fetch(base + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(`${method} ${path} -> ${res.status} ${JSON.stringify(data)}`);
    return data;
  }

  // One fully listened track, reported the way the player reports it.
  async function qualifyingListen() {
    await api("/api/encounter/start", "POST", { source: "queue" });
    await api("/api/encounter/checkpoint", "POST", { position: 100, playing: true });
    await api("/api/encounter/end", "POST", {
      reason: "natural_completion", natural_end: true, position: 200,
    });
    await api("/api/queue/next", "POST", {});
  }

  async function leakedBlinding() {
    const surface = await evaluate(`(() => {
      const study = document.getElementById("view-study");
      const mode = document.getElementById("np-active-mode");
      const armed = document.getElementById("np-armed-mode");
      const status = document.getElementById("status");
      return [study.outerHTML, mode.textContent, armed.textContent, status.textContent].join("\\n");
    })()`);
    return IDENTIFIERS.filter((word) => surface.includes(word));
  }

  async function rateThroughUi(values) {
    check("rating form is on screen", await waitFor("Answer each on a scale of 1 to 7", "rating form"));
    for (const [name, value] of Object.entries(values)) check(`pick ${name}=${value}`, await pick(name, value));
    check("pick no too-soon repeat", await pick("repeated_too_soon", "no"));
    check("rating submitted", await formSubmit("rate"));
  }

  // --- The participant flow ----------------------------------------------------
  console.log("=== set-up screen ===");
  const loaded = cdp.waitEvent("Page.loadEventFired");
  await cdp.send("Page.navigate", { url: `${base}/#study` });
  await loaded;
  check("set-up screen explains the study", await waitFor("Listening study"));
  const setupText = await studyText();
  check("set-up screen names the behaviors being compared",
    setupText.includes("candidate_b") && setupText.includes("weights_only")
    && setupText.includes("fresh_uniform"));
  check("set-up screen explains the validity rule",
    setupText.includes("45") && setupText.includes("10"));
  check("practice banner marks the instance synthetic",
    setupText.includes("Practice instance") && setupText.includes("synthetic"));
  check("set-up submitted", await formSubmit("setup"));

  console.log("\n=== start a session through the UI ===");
  check("start card appears", await waitFor("Start session 1"));
  await setValue("#study-context", "checking the screens");
  await setValue("#study-output", "headphones");
  check("session start submitted", await formSubmit("start"));
  check("active session card appears", await waitFor("is in progress"));
  const activeText = await studyText();
  check("active card shows a blind code and the listen rule",
    activeText.includes("Q01") && activeText.includes("qualifying listens"), "");
  const lock = await evaluate(`(() => ({
    algorithmDisabled: document.getElementById("armed-algorithm").disabled,
    poolDisabled: document.getElementById("pool-select").disabled,
    shuffle: document.getElementById("btn-shuffle").textContent,
    mode: document.getElementById("np-active-mode").textContent,
    armed: document.getElementById("np-armed-mode").textContent }))()`);
  check("the behavior selector is locked during a session", lock.algorithmDisabled === true);
  check("the pool selector is locked during a session", lock.poolDisabled === true);
  check("the Shuffle button says it is logged by the study", lock.shuffle.includes("Reshuffle"));
  check("Now Playing shows the blind code as its mode", lock.mode === "Q01", lock.mode);
  check("Now Playing names no armed behavior during a session",
    !IDENTIFIERS.some((w) => lock.armed.includes(w)), lock.armed);
  check("nothing on screen names a behavior while blinded", (await leakedBlinding()).length === 0,
    (await leakedBlinding()).join(", "));

  console.log("\n=== log an interruption through the UI ===");
  check("interruption form opens", await clickAct("interruption-open"));
  await setValue("#study-kind", "unavoidable_interruption");
  await setValue("#study-int-note", "doorbell");
  check("interruption form submitted", await formSubmit("interruption"));
  check("interruption is confirmed and listed",
    await waitFor("Interruption recorded") && (await studyText()).includes("doorbell"));

  console.log("\n=== listen, then end the session through the UI ===");
  for (let i = 0; i < 10; i++) await qualifyingListen();
  check("end-session button clicked", await clickAct("end"));
  check("rating card appears with the validity line", await waitFor("Rate session Q01")
    && await waitFor("Valid by qualifying listens"));
  check("the interruption decision is asked before rating", await waitFor("Keep this session"));
  check("session kept", await clickAct("keep"));
  await rateThroughUi({
    felt_fresh: 6, pleasantly_surprising: 5, too_predictable: 2,
    overall_enjoyment: 6, would_keep_listening: 7, favorite_balance: 0,
  });
  check("rating recorded", await waitFor("Rating recorded"));

  // The player's own mode selector names the behaviors it can arm for an
  // ordinary shuffle. That is the participant's setting, shown on the set-up
  // screen too, and never the study's assignment, so it is not scanned here.
  const studySurface = () => evaluate(`(() => {
    const study = document.getElementById("view-study");
    const mode = document.getElementById("np-active-mode");
    const status = document.getElementById("status");
    return [study.outerHTML, mode.textContent, status.textContent].join("\\n"); })()`);
  const outsideSession = async () => {
    const surface = await studySurface();
    return IDENTIFIERS.filter((w) => surface.includes(w));
  };

  console.log("\n=== sessions 2 and 3 ===");
  async function runSession(code, enjoyment) {
    check(`start card for ${code}`, await waitFor(`Start session ${Number(code.slice(1))}`));
    await setValue("#study-context", `session ${code}`);
    check("session start submitted", await formSubmit("start"));
    await waitFor("is in progress");
    for (let i = 0; i < 10; i++) await qualifyingListen();
    await clickAct("end");
    await waitFor(`Rate session ${code}`);
    await rateThroughUi({
      felt_fresh: 5, pleasantly_surprising: 5, too_predictable: 3,
      overall_enjoyment: enjoyment, would_keep_listening: 5, favorite_balance: 0,
    });
    await waitFor("Rating recorded");
  }
  await runSession("Q02", 6);
  await runSession("Q03", 4);
  const found = await outsideSession();
  check("nothing in the study view or the queue's own mode names a behavior after three "
    + "blinded sessions", found.length === 0, found.join(", "));

  console.log("\n=== exclude a rated session through the UI, then replace it ===");
  check("block choice card appears", await waitFor("which one would you keep"));
  const thirdSession = (await api("/api/study")).study.blocks[0].sessions[2];
  check("the choice card offers to exclude a rated session",
    await clickActFor("exclude-open", thirdSession.session_id));
  check("the exclusion form opens for the rated session",
    await waitFor(`Exclude session ${thirdSession.blind_code}`));
  await setValue('#study-root form[data-form="exclude"] input[name="note"]', "phone rang for ten minutes");
  check("exclusion submitted", await formSubmit("exclude"));
  check("session excluded and its slot offered again",
    await waitFor("Session excluded") && await waitFor("Start session 4"));
  const afterExclusion = await api("/api/study");
  check("the excluded session is on record with its reason and note",
    afterExclusion.study.blocks[0].sessions.some((s) => s.session_id === thirdSession.session_id
      && s.status === "excluded" && s.exclusion.reason === "technical_failure"
      && s.exclusion.note === "phone rang for ten minutes"));
  await runSession("Q04", 4);

  console.log("\n=== correct a rating, then choose and reveal ===");
  check("the choice card is back for the replaced block", await waitFor("which one would you keep"));
  check("the Blocks table offers to review a rated session",
    await evaluate(`document.querySelectorAll('#study-root [data-act="review"]').length`) === 3);
  const firstSession = (await api("/api/study")).study.blocks[0].sessions[0];
  check("correct-answers button clicked", await clickActFor("correct", firstSession.session_id));
  check("correction form opens with the earlier answers",
    await waitFor("Save correction") && await evaluate(`(() => {
      const checked = document.querySelector('#study-root form input[name="overall_enjoyment"]:checked');
      return checked && checked.value === "6"; })()`));
  const original = await studyText();
  check("the original answers and their submission time stay readable",
    original.includes("Original answers, as first submitted") && original.includes("It felt fresh"));
  await pick("overall_enjoyment", 7);
  await setValue("#study-correct-reason", "misread the question");
  check("correction submitted", await formSubmit("correct"));
  check("correction saved", await waitFor("Correction saved"));
  check("choice card notes the corrected rating",
    (await studyText()).includes("overall enjoyment 7") && (await studyText()).includes("corrected 1 time"));
  check("block choice submitted without picking is refused",
    await formSubmit("choice") && await waitFor("Choose one of the three sessions"));
  await pick("chosen", (await api("/api/study")).study.blocks[0].sessions[1].session_id);
  check("block choice submitted", await formSubmit("choice"));
  const stillHidden = await outsideSession();
  check("choice recorded, still blinded", await waitFor("Choice recorded") && stillHidden.length === 0,
    stillHidden.join(", "));
  check("reveal button clicked", await clickAct("reveal"));
  check("behaviors revealed", await waitFor("Behaviors revealed"));
  const revealedText = await studyText();
  const named = IDENTIFIERS.filter((w) => ["candidate_b", "weights_only", "fresh_uniform"].includes(w)
    && revealedText.includes(w));
  check("the Blocks table now names all three behaviors", named.length === 3, named.join(", "));
  check("a revealed block offers no correction or exclusion control",
    await evaluate(`document.querySelectorAll(
      '#study-root [data-act="review"], #study-root [data-act="correct"], #study-root [data-act="exclude-open"]').length`) === 0);

  console.log("\n=== evidence ===");
  check("scorecard toggle clicked", await clickAct("scorecard"));
  check("scorecard is shown", await waitFor("Scored-session scorecard")
    && (await studyText()).includes("SYNTHETIC EVIDENCE"));
  const download = await fetch(`${base}/api/study/export`);
  check("evidence package downloads", download.ok
    && (download.headers.get("content-type") || "").includes("zip"));

  console.log("\n=== page health ===");
  check("no uncaught script error in the page", pageErrors.length === 0, pageErrors.join(" | "));
  await shutdown(failures.length ? 1 : 0);
} catch (err) {
  check("the browser run completed", false, String(err && err.message || err));
  await shutdown(1);
}
