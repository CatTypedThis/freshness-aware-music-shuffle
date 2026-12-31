// Participant-path check of the Study view without a browser (ticket 16).
//
// Loads the real static/study.js in Node over a minimal stand-in for the DOM
// and drives its own click and submit handlers, against an isolated fixture
// server that study_ui_shim_check.py boots. Every step asserts on the HTML
// the view actually rendered, and on what the server then holds.
//
// This proves the handlers and the rendered controls, not layout or a real
// browser's form behaviour; study_ui_check.py is the browser run.
//
// Usage: node study_ui_shim_check.mjs <base-url> <path to study.js>

import { readFileSync } from "node:fs";
import { runInThisContext } from "node:vm";

const [base, scriptPath] = process.argv.slice(2);
if (!base || !scriptPath) {
  console.error("usage: node study_ui_shim_check.mjs <base-url> <study.js>");
  process.exit(2);
}

const IDENTIFIERS = [
  "candidate_b", "candidate_a", "weights_only", "fresh_uniform", "oldest_first",
  "Candidate", "Weights Only", "Fresh Uniform", "Oldest First",
];

let passed = 0;
const failures = [];
function check(label, ok, detail = "") {
  if (ok) passed += 1; else failures.push(label);
  console.log(`  [${ok ? "ok" : "FAIL"}] ${label}${detail ? `  (${detail})` : ""}`);
}

// --- Stand-in for just enough of the page --------------------------------------

const listeners = {};
const elements = {};
const root = {
  innerHTML: "",
  addEventListener(type, handler) {
    (listeners[type] ||= []).push(handler);
  },
  scrollIntoView() {},
};

globalThis.window = {
  location: { hash: "#study" },
  confirm: () => true,
  setInterval: () => 0,
  clearInterval: () => {},
};
globalThis.document = {
  getElementById(id) {
    if (id === "study-root") return root;
    return (elements[id] ||= {
      disabled: false, textContent: "", hidden: false, classList: { contains: () => true },
    });
  },
  querySelector: () => null,
  querySelectorAll: () => [],
};
globalThis.escapeHtml = (text) => String(text)
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const pageFetch = globalThis.fetch;
globalThis.fetch = (path, options) => pageFetch(new URL(path, base).href, options);

// A submitted form as the view reads it: its data attributes, the fields a
// participant filled in, and the radios a participant picked.
globalThis.FormData = class {
  constructor(form) { this.fields = form.fields; }
  entries() { return Object.entries(this.fields); }
};
function form(kind, sessionId, fields, picked = {}) {
  return {
    dataset: { form: kind, session: sessionId, block: fields.block },
    fields,
    querySelector(selector) {
      const radio = selector.match(/^input\[name="([^"]+)"\]:checked$/);
      if (radio) return picked[radio[1]] === undefined ? null : { value: String(picked[radio[1]]) };
      const field = selector.match(/(?:input|textarea|select)\[name="([^"]+)"\](:checked)?$/);
      if (!field) return null;
      if (field[2]) return picked[field[1]] === undefined ? null : { value: String(picked[field[1]]) };
      return { value: fields[field[1]] ?? "" };
    },
  };
}

// --- Driving the view ----------------------------------------------------------

const html = () => root.innerHTML;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function waitFor(needle, label = needle) {
  for (let i = 0; i < 100; i++) {
    if (html().includes(needle)) return true;
    await sleep(20);
  }
  check(`view renders: ${label}`, false, `last html: ${html().slice(0, 400)}`);
  return false;
}
async function click(act, sessionId) {
  const target = { dataset: { act, session: sessionId } };
  for (const handler of listeners.click || []) {
    await handler({ target: { closest: (selector) => (selector === "[data-act]" ? target : null) } });
  }
  await sleep(20);
}
async function submit(submitted) {
  for (const handler of listeners.submit || []) await handler({ target: submitted, preventDefault() {} });
  await sleep(20);
}
const count = (fragment) => html().split(fragment).length - 1;
const controlsFor = (sessionId) => count(`data-session="${sessionId}"`);
const leaked = () => IDENTIFIERS.filter((word) => html().includes(word));
async function reload() { await globalThis.window.loadStudy(); }

async function api(path, method = "GET", body) {
  const res = await pageFetch(base + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(`${method} ${path} -> ${res.status} ${JSON.stringify(data)}`);
  return data;
}
async function qualifyingListen() {
  await api("/api/encounter/start", "POST", { source: "queue" });
  await api("/api/encounter/checkpoint", "POST", { position: 100, playing: true });
  await api("/api/encounter/end", "POST", { reason: "natural_completion", natural_end: true, position: 200 });
  await api("/api/queue/next", "POST", {});
}
const ANSWERS = {
  felt_fresh: 6, pleasantly_surprising: 5, too_predictable: 2, overall_enjoyment: 6,
  would_keep_listening: 7, favorite_balance: 1, repeated_too_soon: false,
  implicated_track_id: null, note: "sounded varied",
};
async function ratedSession(enjoyment = 6) {
  const started = await api("/api/study/sessions/start", "POST",
    { context: "shim check", output: "headphones" });
  for (let i = 0; i < 10; i++) await qualifyingListen();
  await api("/api/study/sessions/end", "POST", {});
  await api("/api/study/sessions/feedback", "POST",
    { session_id: started.session.session_id, answers: { ...ANSWERS, overall_enjoyment: enjoyment } });
  return started.session.session_id;
}
const sessionOf = async (sessionId) => (await api("/api/study")).study.blocks[0].sessions
  .find((s) => s.session_id === sessionId);

// --- The participant paths -------------------------------------------------------

runInThisContext(readFileSync(scriptPath, "utf8"));
await sleep(100);
check("view loaded with no study", await waitFor("Listening study"));
check("nothing names a behavior on the empty view", leaked().length === 0, leaked().join(", "));

const first = await ratedSession(6);
await reload();
console.log("\n=== a rated session in an unfinished block can be reviewed ===");
check("the Blocks table offers Review for the one rated session", count('data-act="review"') === 1
  && html().includes(`data-act="review" data-session="${first}"`));
await click("review", first);
check("Review opens the correction form for that session",
  html().includes(`<form data-form="correct" data-session="${first}"`)
  && await waitFor("Save correction"));
check("the form shows the answers as first submitted, with the original pick checked",
  await waitFor("Original answers, as first submitted")
  && /name="overall_enjoyment" value="6" checked/.test(html()));
check("the same card offers exclusion in a collapsed box",
  html().includes('<details class="study-details">') && html().includes("Exclude this session instead"));
check("nothing names a behavior on the review card", leaked().length === 0, leaked().join(", "));
await click("form-cancel");
check("Cancel closes the form", !html().includes('data-form="correct"'));

const second = await ratedSession(5);
const third = await ratedSession(4);
await reload();
console.log("\n=== a rated session can be excluded from the choice card ===");
check("the choice card offers correction and exclusion for all three rated sessions",
  await waitFor("which one would you keep") && count('data-act="correct"') === 3
  && count('data-act="exclude-open"') === 3);
await click("exclude-open", third);
check("the exclusion form opens for the chosen rated session",
  html().includes(`<form data-form="exclude" data-session="${third}"`)
  && await waitFor(`Exclude session Q03`));
check("the exclusion form offers every reason", ["technical_failure", "unavoidable_interruption", "other"]
  .every((reason) => html().includes(`<option value="${reason}">`)));
await submit(form("exclude", third, { reason: "unavoidable_interruption", note: "phone rang for ten minutes" }));
check("the view confirms the exclusion", await waitFor("Session excluded"));
const excluded = await sessionOf(third);
check("the server holds the exclusion with its reason and note",
  excluded.status === "excluded" && excluded.exclusion.reason === "unavoidable_interruption"
  && excluded.exclusion.note === "phone rang for ten minutes", JSON.stringify(excluded.exclusion));
check("the excluded session keeps its answers on record and its slot is offered again",
  excluded.feedback.submitted === true && await waitFor("Start session 4"));
check("no control remains for the excluded session", controlsFor(third) === 0,
  [...html().matchAll(new RegExp(`data-act="[a-z-]+" data-session="${third}"`, "g"))]
    .map((m) => m[0]).join(" | "));
check("the choice card waits for the replacement", !html().includes("which one would you keep"));

const replacement = await ratedSession(7);
await reload();
console.log("\n=== a rated session's answers can be corrected ===");
check("the choice card is back with Review offered for every rated session",
  await waitFor("which one would you keep") && count('data-act="review"') === 3, String(count('data-act="review"')));
await click("correct", first);
check("the correction form opens with the original answers",
  html().includes(`<form data-form="correct" data-session="${first}"`)
  && await waitFor("Original answers, as first submitted")
  && /name="overall_enjoyment" value="6" checked/.test(html()));
await submit(form("correct", first,
  { note: "sounded varied", reason: "misread the question", implicated_track_id: "" },
  { felt_fresh: 6, pleasantly_surprising: 5, too_predictable: 2, overall_enjoyment: 7,
    would_keep_listening: 7, favorite_balance: 1, repeated_too_soon: "no" }));
check("the view confirms the correction", await waitFor("Correction saved"));
const corrected = await sessionOf(first);
check("the server keeps the original answers, the corrected answers and the reason",
  corrected.feedback.original_answers.overall_enjoyment === 6
  && corrected.feedback.answers.overall_enjoyment === 7
  && corrected.feedback.corrections.length === 1
  && corrected.feedback.corrections[0].reason === "misread the question"
  && corrected.status === "complete", JSON.stringify(corrected.feedback.corrections));
check("the choice card reflects the corrected rating and says so",
  (await waitFor("corrected 1 time")) && /Q01[\s\S]*overall enjoyment 7/.test(html()));
await click("correct", first);
check("reopening shows the current answers, the originals and the correction on record",
  await waitFor("Current answers") && await waitFor("Original answers, as first submitted")
  && await waitFor("Corrections on record:") && html().includes("misread the question")
  && /name="overall_enjoyment" value="7" checked/.test(html()));
await submit(form("correct", first, { note: "", reason: "" },
  { felt_fresh: 6, pleasantly_surprising: 5, too_predictable: 2, overall_enjoyment: 7,
    would_keep_listening: 7, favorite_balance: 1, repeated_too_soon: "no" }));
check("a correction without a reason is refused before anything is sent",
  (await waitFor("Say why you are correcting the answer."))
  && (await sessionOf(first)).feedback.corrections.length === 1,
  `corrections=${(await sessionOf(first)).feedback.corrections.length}`);
await click("form-cancel");

console.log("\n=== a sealed block offers nothing to change ===");
await api("/api/study/blocks/choice", "POST", { block: 1, chosen_session_id: second });
await api("/api/study/blocks/reveal", "POST", { block: 1 });
await reload();
check("the Blocks table names the behavior of every session in the revealed block",
  count('class="study-behavior"') === 4, String(count('class="study-behavior"')));
check("no review, correction or exclusion control is rendered after the reveal",
  count('data-act="review"') + count('data-act="correct"') + count('data-act="exclude-open"') === 0);
await click("review", first);
check("a stale Review click is told the session can no longer change",
  await waitFor("This session can no longer be changed here"));

console.log(`\nstudy_ui_shim_check: ${passed} passed, ${failures.length} failed.`);
for (const item of failures) console.log(`  FAILED: ${item}`);
process.exit(failures.length ? 1 : 0);
