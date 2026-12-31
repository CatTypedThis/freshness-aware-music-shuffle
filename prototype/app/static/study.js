// Study view for the scored-session validation harness (ticket 16).
//
// The participant flow, in order:
//   set up the study -> start a session -> listen -> end the session ->
//   rate it -> after three sessions, choose one for everyday use -> reveal
//   that block -> repeat for the next block.
//
// Blinding rule for this file: it never decides what is blinded. The server
// sends only what the participant may see, so this file holds no algorithm
// name of its own and does no filtering of its own. It only renders.

(function () {
  "use strict";

  const root = document.getElementById("study-root");
  const REFRESH_MS = 15000;

  let view = null; // last /api/study response
  let pools = []; // choices for the set-up form
  let ui = freshUi(); // what the participant has open on screen
  let scorecardText = null;
  let busy = false; // a request is in flight
  let timer = null;
  let message = null; // { kind: "error" | "ok", text }

  const STATUS_TEXT = {
    active: "in progress",
    awaiting_feedback: "needs your rating",
    complete: "rated, valid",
    invalid: "not valid, replaced",
    excluded: "excluded, replaced",
    unscorable: "unscorable, replaced",
  };
  const READONLY_TEXT = {
    store_is_synthetic: "This data directory holds synthetic evidence, so it cannot record a genuine study.",
    store_is_genuine: "This data directory holds genuine study evidence, so a practice instance cannot write to it.",
    epoch_mismatch: "The usage journal was reset after this study began, so the study cannot continue.",
    protocol_mismatch: "This study was set up under a different protocol version, so it cannot continue on this build.",
    evidence_chain_broken: "The study evidence has been altered or damaged. It can be viewed and exported, but not changed.",
  };
  const INTERRUPTION_KINDS = [
    ["unavoidable_interruption", "Unavoidable interruption"],
    ["technical_failure", "Technical failure"],
    ["other", "Other pause"],
  ];
  const EXCLUSION_REASONS = [
    ["technical_failure", "Technical failure"],
    ["unavoidable_interruption", "Unavoidable interruption"],
    ["other", "Other"],
  ];
  const OUTPUTS = [
    ["headphones", "Headphones"],
    ["speakers", "Speakers"],
    ["bluetooth", "Bluetooth"],
    ["other", "Other"],
  ];
  // Plain questions for the protocol's rating keys.
  const QUESTION_LABELS = {
    felt_fresh: "It felt fresh",
    pleasantly_surprising: "It was pleasantly surprising",
    too_predictable: "It was too predictable",
    overall_enjoyment: "I enjoyed it",
    would_keep_listening: "I would keep listening",
  };

  function freshUi() {
    return { interruptionOpen: false, correcting: null, excluding: null, excludeOpen: false, questionnaire: null };
  }

  // --- Small helpers -------------------------------------------------------

  function esc(value) {
    return escapeHtml(value == null ? "" : String(value));
  }

  function human(code) {
    return String(code == null ? "" : code).replace(/_/g, " ");
  }

  function when(iso) {
    if (!iso) return "";
    return new Date(iso).toLocaleString(undefined, {
      year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  }

  function minutes(seconds) {
    if (typeof seconds !== "number") return "";
    return `${(seconds / 60).toFixed(1)} min`;
  }

  function isActive() {
    return !!(view && view.study && view.study.active);
  }

  function isReadonly() {
    return !!(view && view.readonly_reason);
  }

  function disabled() {
    return isReadonly() ? " disabled" : "";
  }

  function findSession(sessionId) {
    if (!view || !view.study) return null;
    for (const block of view.study.blocks) {
      for (const session of block.sessions) {
        if (session.session_id === sessionId) return session;
      }
    }
    return null;
  }

  function findBlock(number) {
    if (!view || !view.study) return null;
    return view.study.blocks.find((b) => b.block === number) || null;
  }

  // The session whose rating form is on screen, if any.
  function rateFormSessionId() {
    if (!view || !view.study) return null;
    for (const sessionId of view.study.pending.feedback) {
      const session = findSession(sessionId);
      if (session && session.can_rate && !session.needs_decision
          && !session.feedback.submitted) return sessionId;
    }
    return null;
  }

  // A re-render would wipe anything typed but not sent, so the auto-refresh
  // stays away while a form is open.
  function formIsOpen() {
    return ui.interruptionOpen || !!ui.correcting || !!ui.excluding || ui.excludeOpen
      || !!rateFormSessionId();
  }

  // --- Server ----------------------------------------------------------------

  async function request(path, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    try {
      const res = await fetch(path, opts);
      const raw = await res.text();
      let data = null;
      try {
        data = JSON.parse(raw);
      } catch (err) {
        data = null;
      }
      return { ok: res.ok, status: res.status, data };
    } catch (err) {
      return { ok: false, status: 0, data: { message: "The study did not answer. Try again." } };
    }
  }

  async function load() {
    const res = await request("/api/study");
    if (!res.ok || !res.data) {
      root.innerHTML = `<div class="study-card"><p class="study-message error">${
        esc((res.data && res.data.message) || "The study could not be loaded.")}</p></div>`;
      view = null;
      return;
    }
    view = res.data;
    // A session picked for review may be gone from the refreshed view.
    if ((ui.correcting && !findSession(ui.correcting))
      || (ui.excluding && !findSession(ui.excluding))) ui = freshUi();
    if (!view.study) {
      const poolList = await request("/api/pools");
      pools = (poolList.ok && poolList.data && poolList.data.pools) || [];
    }
    // A rating or correction form needs the questionnaire for that session.
    const wanted = ui.correcting || rateFormSessionId();
    if (wanted && (!ui.questionnaire || ui.questionnaire.session_id !== wanted)) {
      const questionnaire = await request(
        `/api/study/sessions/${encodeURIComponent(wanted)}/questionnaire`);
      ui.questionnaire = questionnaire.ok ? { session_id: wanted, data: questionnaire.data } : null;
    }
    render();
  }

  // After any change the player's own controls must follow the study state.
  async function refreshAll() {
    await load();
    syncPlayerControls();
    if (typeof refreshState === "function") await refreshState();
    if (typeof loadNowPlaying === "function") await loadNowPlaying();
    if (typeof loadQueue === "function") await loadQueue();
  }

  // Perform one study action, then show the result.
  async function act(path, body, okText) {
    busy = true;
    const res = await request(path, "POST", body);
    busy = false;
    if (!res.ok) {
      message = { kind: "error", text: (res.data && res.data.message) || "That did not work. Try again." };
      await load();
      return false;
    }
    message = okText ? { kind: "ok", text: okText } : null;
    ui = freshUi();
    scorecardText = null;
    await refreshAll();
    root.scrollIntoView({ block: "start" });
    return true;
  }

  // --- Player hooks (app.js calls these) ---------------------------------------

  function syncPlayerControls() {
    const active = isActive();
    for (const id of ["armed-algorithm", "pool-select"]) {
      const el = document.getElementById(id);
      if (el) el.disabled = active;
    }
    const shuffle = document.getElementById("btn-shuffle");
    if (shuffle) shuffle.textContent = active ? "▶ Reshuffle (logged by the study)" : "▶ Shuffle";
    const hint = document.getElementById("study-lock-hint");
    if (hint) {
      hint.textContent = active
        ? "The study assigns the queue behavior and keeps the pool fixed during a scored session."
        : "";
      hint.hidden = !active;
    }
  }

  // Everything the player needs to know about the study, in one place.
  window.studyHooks = {
    isActive,
    onPlayerStateChanged: syncPlayerControls,
  };

  async function openStudy() {
    await load();
    syncPlayerControls();
    startTimer();
  }
  window.loadStudy = openStudy;

  function startTimer() {
    stopTimer();
    timer = setInterval(async () => {
      if (formIsOpen() || busy || !studyViewVisible()) return;
      await load();
    }, REFRESH_MS);
  }

  function stopTimer() {
    if (timer) clearInterval(timer);
    timer = null;
  }

  function studyViewVisible() {
    const section = document.getElementById("view-study");
    return !!(section && section.classList.contains("active"));
  }

  document.querySelectorAll("#nav button").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.view !== "study") stopTimer();
    });
  });

  // --- Rendering --------------------------------------------------------------

  function render() {
    const parts = [banner()];
    if (message) {
      parts.push(`<p class="study-message ${esc(message.kind)}">${esc(message.text)}</p>`);
    }
    if (!view.study) {
      parts.push(setupCard());
    } else {
      parts.push(progressCard());
      parts.push(...actionCards());
      parts.push(blocksTable());
      parts.push(exportCard());
    }
    root.innerHTML = parts.join("");
  }

  function banner() {
    if (view.evidence_class === "synthetic") {
      return `<div class="study-banner synthetic"><strong>Practice instance.</strong> Sessions recorded here are marked
        <strong>synthetic</strong> and never count as study evidence. <span class="study-muted">(origin: ${esc(view.origin)})</span></div>`;
    }
    return `<div class="study-banner genuine"><strong>Genuine study evidence.</strong> Sessions recorded here count as real
      listening evidence. <span class="study-muted">(origin: ${esc(view.origin)})</span></div>`;
  }

  function readonlyNotice() {
    if (!isReadonly()) return "";
    const text = READONLY_TEXT[view.readonly_reason] || "The study cannot be changed here.";
    return `<div class="study-banner readonly"><strong>Read-only.</strong> ${esc(text)}</div>`;
  }

  function setupCard() {
    const protocol = view.protocol || {};
    const arms = (protocol.arms || []).map(
      (arm) => `<li><strong>${esc(arm.id)}</strong> <span class="study-muted">(${esc(human(arm.role))})</span></li>`,
    );
    const validity = protocol.validity || {};
    const options = pools.map(
      (p) => `<option value="${esc(p.pool_id)}">${esc(p.name)} (${esc(p.track_count)} tracks)</option>`).join("");
    return `
      <div class="study-card">
        <h2>Listening study</h2>
        <p>This is an 18-session listening study that compares three queue behaviors. You are not told which behavior a
        session used until its block is finished.</p>
        <ol class="study-steps">
          <li><strong>Start a session</strong> and listen as you normally would. Each session shows only a code, such as Q01.</li>
          <li><strong>Listen until the session counts.</strong> It counts once it lasts ${esc(validity.min_minutes || 45)} minutes,
            or once ${esc(validity.min_qualifying_listened || 10)} tracks have been fully listened to. Skips, pauses, queue
            edits, and reshuffles are all fine. They are logged, not judged.</li>
          <li><strong>Rate the session.</strong> A few 1-to-7 questions, your favorites balance, and whether anything
            repeated too soon.</li>
          <li><strong>After three sessions, choose one.</strong> Pick the session whose queue you would prefer for everyday
            use. Only then are the three behaviors of that block revealed.</li>
        </ol>
        <p class="study-muted">Spread the sessions over at least two weeks. A session that fails for technical reasons, or
        is interrupted by something unavoidable, is replaced rather than scored.</p>
        ${readonlyNotice()}
        <form data-form="setup" class="study-form">
          <label for="study-pool">Shuffle pool used for the whole study</label>
          <select id="study-pool" name="pool_id" required>${options}</select>
          <div class="study-field-label">Queue behaviors compared</div>
          <ul class="study-arms">${arms.join("")}</ul>
          <p class="study-warning">Setting up the study freezes the pool, the behaviors, and their order for all 18
          sessions. This cannot be changed afterwards.</p>
          <button type="submit" class="study-button primary"${disabled()}>Set up the study</button>
        </form>
      </div>`;
  }

  function progressCard() {
    const study = view.study;
    const counts = study.counts;
    const target = study.blocks_total * study.sessions_per_block;
    const integrity = view.integrity || {};
    return `
      <div class="study-card study-progress">
        <div>
          <h2>Listening study</h2>
          <p class="study-muted">${esc(counts.valid)} of ${esc(target)} rated valid sessions
            <span class="study-muted">·</span> ${esc(counts.revealed)} of ${esc(study.blocks_total)} blocks revealed
            <span class="study-muted">·</span> ${esc(counts.excluded)} excluded,
            ${esc(counts.invalid)} not valid, ${esc(counts.unscorable)} unscorable</p>
        </div>
        <p>Each block holds three sessions with three different queue behaviors in random order. You see only a code
        such as Q01. The behaviors of a block are revealed after you rate all three sessions and choose one for
        everyday use.</p>
        ${integrity.chain_ok === false
          ? `<div class="study-banner readonly"><strong>Evidence damaged.</strong> The study's own tamper check failed
            (${esc(integrity.chain_problem || "unknown problem")}). Nothing after the damage can be scored.</div>`
          : ""}
        ${readonlyNotice()}
      </div>`;
  }

  function sessionChip(session) {
    const label = STATUS_TEXT[session.status] || human(session.status);
    return `<span class="study-chip ${esc(session.status)}"><strong>${esc(session.blind_code)}</strong> ${esc(label)}</span>`;
  }

  function validityLine(session) {
    const validity = session.validity || {};
    if (session.status === "active") {
      return `Valid once it lasts ${esc(validity.min_minutes)} min or reaches ${esc(validity.min_qualifying_listened)} qualifying listens.`;
    }
    if (session.status === "unscorable") {
      const problems = (validity.integrity_problems || []).map(human).join(", ");
      return `Not scorable: the evidence could not be trusted (${esc(problems)}). It does not count and will be replaced.`;
    }
    const summary = `${esc(minutes(validity.duration_seconds))}, ${esc(validity.qualifying_listened)} qualifying listens`;
    if (validity.meets_rule) {
      const how = { both: "on both counts", duration: "by duration", qualifying_listens: "by qualifying listens" }[validity.basis];
      return `Valid ${esc(how)}: ${summary}.`;
    }
    return `Not valid: ${summary} is short of both ${esc(validity.min_minutes)} min and
      ${esc(validity.min_qualifying_listened)} qualifying listens. It does not count and will be replaced.`;
  }

  // The action area shows what the participant needs to do next, in order.
  function actionCards() {
    const study = view.study;
    const pending = study.pending;
    const cards = [];
    const review = reviewCard();
    if (review) cards.push(review);
    if (study.active) cards.push(activeCard(study.active));
    for (const sessionId of pending.feedback) cards.push(feedbackCard(findSession(sessionId)));
    for (const blockNumber of pending.block_choice) cards.push(choiceCard(blockNumber));
    for (const blockNumber of pending.reveal) cards.push(revealCard(blockNumber));
    if (!study.active && study.next) cards.push(startCard(study.next));
    if (study.extension_available) cards.push(extensionCard());
    return cards;
  }

  function interruptionsList(session) {
    if (!session.interruptions.length) return "";
    const items = session.interruptions.map(
      (i) => `<li>${esc(when(i.at))}: ${esc(human(i.kind))}${i.note ? ` (${esc(i.note)})` : ""}</li>`,
    );
    return `<div class="study-note"><span>Logged interruptions:</span><ul>${items.join("")}</ul></div>`;
  }

  function activeCard(session) {
    const validity = session.validity || {};
    return `
      <div class="study-card study-active">
        <h2>Session ${esc(session.number)} is in progress</h2>
        <p class="study-muted">Block ${esc(session.block)} <span class="study-muted">·</span> queue ${esc(session.blind_code)}
          <span class="study-muted">·</span> started ${esc(when(session.started_at))}
          <span class="study-muted">·</span> context: ${esc(session.context)}
          <span class="study-muted">·</span> output: ${esc(session.output)}</p>
        <p class="study-live"><strong>${esc(minutes(validity.duration_seconds))}</strong>
          <span class="study-muted">·</span> <strong>${esc(validity.qualifying_listened)}</strong> of
          ${esc(validity.min_qualifying_listened)} qualifying listens</p>
        <p>${esc(validityLine(session))} Listen in the Now Playing tab. This page keeps its clock running.</p>
        ${interruptionsList(session)}
        ${ui.interruptionOpen ? interruptionFormHtml() : ""}
        <div class="study-actions">
          ${ui.interruptionOpen ? "" : `<button type="button" class="study-button" data-act="interruption-open">Log an interruption</button>`}
          <button type="button" class="study-button danger" data-act="end"${disabled()}>End session</button>
        </div>
      </div>`;
  }

  function interruptionFormHtml() {
    return `
      <form data-form="interruption" class="study-form study-inline-form">
        <label for="study-kind">What kind of interruption was it?</label>
        <select id="study-kind" name="kind">
          ${INTERRUPTION_KINDS.map(([value, label]) => `<option value="${esc(value)}">${esc(label)}</option>`).join("")}
        </select>
        <label for="study-int-note">Note (optional)</label>
        <input id="study-int-note" name="note" type="text" maxlength="200" />
        <div class="study-actions">
          <button type="submit" class="study-button"${disabled()}>Record interruption</button>
          <button type="button" class="study-button quiet" data-act="form-cancel">Cancel</button>
        </div>
        <p class="study-muted">An unavoidable interruption or a technical failure may invalidate the session. You decide
        at the end whether to exclude it or keep it.</p>
      </form>`;
  }

  function feedbackCard(session) {
    if (!session) return "";
    const feedback = session.feedback;
    const parts = [`
      <div class="study-card">
        <h2>Rate session ${esc(session.blind_code)}</h2>
        <p class="study-muted">Session ${esc(session.number)} <span class="study-muted">·</span> block ${esc(session.block)}
          <span class="study-muted">·</span> ${esc(when(session.started_at))}</p>
        <p class="study-validity ${esc(session.status)}">${esc(validityLine(session))}</p>`];
    parts.push(interruptionsList(session));
    if (session.restarts) {
      parts.push(`<div class="study-note">The app restarted ${esc(session.restarts)} time(s) during this session.</div>`);
    }
    if (session.needs_decision && session.can_keep) parts.push(decisionBox(session));
    // The questionnaire waits for the decision: a form filled in before it
    // would be wiped when the view redraws after Keep or Exclude.
    if (session.can_rate && session.needs_decision) {
      parts.push(`<p class="study-muted">Rate or skip this session once you have kept it.</p>`);
    } else if (session.can_rate && ui.questionnaire && ui.questionnaire.session_id === session.session_id) {
      parts.push(questionnaireForm(session, false));
      if (session.status !== "awaiting_feedback") parts.push(skipBox(session));
    } else if (session.can_rate) {
      parts.push(`<p class="study-message error">The questionnaire could not be loaded. Reload the page.</p>`);
    }
    if (session.can_exclude) parts.push(exclusionBox(session));
    parts.push("</div>");
    return parts.join("");
  }

  function decisionBox(session) {
    return `<div class="study-decision">
      <p><strong>You logged an interruption or a restart in this session.</strong> If it invalidated the session, exclude
      it below: the session will be replaced. If it did not, keep it and rate it as normal.</p>
      <button type="button" class="study-button" data-act="keep" data-session="${esc(session.session_id)}"${disabled()}>Keep this session</button>
    </div>`;
  }

  function skipBox(session) {
    return `<div class="study-actions">
      <button type="button" class="study-button quiet" data-act="skip" data-session="${esc(session.session_id)}">Skip the questionnaire</button>
    </div>`;
  }

  // A session picked from a review list, with the form the participant
  // opened for it. Only the server's can_correct and can_exclude decide what
  // is offered.
  function reviewCard() {
    const sessionId = ui.correcting || ui.excluding;
    if (!sessionId) return "";
    const session = findSession(sessionId);
    if (!session) return "";
    const excluding = !ui.correcting || (!session.can_correct && session.can_exclude);
    const allowed = excluding ? session.can_exclude : session.can_correct;
    const verb = excluding ? "Exclude" : "Correct";
    const parts = [`
      <div class="study-card">
        <h2>${verb} session ${esc(session.blind_code)}</h2>
        <p class="study-muted">Session ${esc(session.number)} <span class="study-muted">·</span> block ${esc(session.block)}
          <span class="study-muted">·</span> ${esc(when(session.started_at))}</p>
        <p class="study-validity ${esc(session.status)}">${esc(validityLine(session))}</p>`];
    if (!allowed) {
      parts.push(`<p class="study-message error">This session can no longer be changed here. Its block is sealed or
        revealed, or it was already excluded.</p>
        <div class="study-actions"><button type="button" class="study-button quiet" data-act="form-cancel">Close</button></div>`);
    } else if (excluding) {
      parts.push(exclusionBox(session, true));
      parts.push(`<div class="study-actions"><button type="button" class="study-button quiet" data-act="form-cancel">Cancel</button></div>`);
    } else {
      if (session.feedback.corrections.length) parts.push(answersNote("Current answers", session.feedback.answers));
      parts.push(answersNote("Original answers, as first submitted", session.feedback.original_answers,
        session.feedback.submitted_at));
      const history = session.feedback.corrections.map(
        (c) => `<li>${esc(when(c.at))}: ${esc(c.reason)}</li>`,
      );
      if (history.length) {
        parts.push(`<div class="study-note"><span>Corrections on record:</span><ul>${history.join("")}</ul></div>`);
      }
      if (ui.questionnaire && ui.questionnaire.session_id === session.session_id) {
        parts.push(questionnaireForm(session, true));
      } else {
        parts.push(`<p class="study-message error">The questionnaire could not be loaded. Reload the page.</p>`);
      }
      if (session.can_exclude) parts.push(exclusionBox(session, false));
    }
    parts.push("</div>");
    return parts.join("");
  }

  // One set of answers as a two-column table.
  function answersNote(title, answers, at) {
    if (!answers) return "";
    const tracks = (ui.questionnaire && ui.questionnaire.data.played_tracks) || [];
    const track = tracks.find((t) => t.track_id === answers.implicated_track_id);
    const rows = Object.keys(QUESTION_LABELS).map((key) => [QUESTION_LABELS[key], answers[key]]);
    rows.push(["My favorites came up", answers.favorite_balance]);
    rows.push(["Something repeated too soon", answers.repeated_too_soon ? "Yes" : "No"]);
    if (answers.repeated_too_soon) {
      rows.push(["The track that repeated", track ? track.title : answers.implicated_track_id || "(not sure)"]);
    }
    if (answers.note) rows.push(["Note", answers.note]);
    const stamp = at ? `, ${esc(when(at))}` : "";
    return `<div class="study-note"><span>${esc(title)}${stamp}:</span>
      <table class="study-blocks"><tbody>${
        rows.map(([label, value]) => `<tr><td>${esc(label)}</td><td>${esc(value)}</td></tr>`).join("")}</tbody></table></div>`;
  }

  function scaleRow(key, label, min, max, lowAnchor, highAnchor, value, neutral) {
    const options = [];
    for (let n = min; n <= max; n++) {
      const checked = value === n ? " checked" : "";
      const mark = neutral === n ? ' class="neutral"' : "";
      options.push(`<label class="study-scale-option"><input type="radio" name="${esc(key)}" value="${n}"${checked} />
        <span${mark}>${n}</span></label>`);
    }
    return `<div class="study-rating">
      <div class="study-rating-label">${esc(label)}</div>
      <div class="study-scale">${options.join("")}</div>
      <div class="study-anchors"><span>${esc(lowAnchor)}</span><span>${esc(highAnchor)}</span></div>
    </div>`;
  }

  function questionnaireForm(session, isCorrection) {
    const definition = ui.questionnaire.data.questionnaire;
    const answers = (isCorrection && session.feedback.answers) || {};
    const rows = (definition.ratings || []).map(
      (q) => scaleRow(q.key, QUESTION_LABELS[q.key] || human(q.key), q.min, q.max,
        q.low_anchor, q.high_anchor, answers[q.key]),
    );
    const balance = definition.favorite_balance;
    rows.push(scaleRow("favorite_balance", "My favorites came up", balance.min, balance.max,
      balance.low_anchor, balance.high_anchor, answers.favorite_balance, balance.neutral));
    const repeated = answers.repeated_too_soon ? "yes" : "no";
    const tracks = ui.questionnaire.data.played_tracks || [];
    const trackOptions = tracks.map(
      (t) => `<option value="${esc(t.track_id)}"${answers.implicated_track_id === t.track_id ? " selected" : ""}>${
        esc(t.title)} <span class="study-muted">·</span> ${esc(t.artist)}</option>`).join("");
    return `
      <form data-form="${isCorrection ? "correct" : "rate"}" data-session="${esc(session.session_id)}" class="study-form">
        <p class="study-field-label">Answer each on a scale of 1 to 7.</p>
        ${rows.join("")}
        <fieldset class="study-field">
          <legend>Did something repeat too soon?</legend>
          <label class="study-radio"><input type="radio" name="repeated_too_soon" value="no"${repeated === "no" ? " checked" : ""} /> No</label>
          <label class="study-radio"><input type="radio" name="repeated_too_soon" value="yes"${repeated === "yes" ? " checked" : ""} /> Yes</label>
          <label class="study-track-pick" data-track-wrap${repeated === "yes" ? "" : " hidden"}>Which track?
            <select name="implicated_track_id"><option value="">(not sure)</option>${trackOptions}</select></label>
        </fieldset>
        <label for="${isCorrection ? "study-correct-note" : "study-note"}">Anything else worth
          remembering? (optional)</label>
        <textarea id="${isCorrection ? "study-correct-note" : "study-note"}" name="note" rows="2"
          maxlength="2000">${esc(answers.note)}</textarea>
        ${isCorrection ? `<label for="study-correct-reason">Why are you correcting the answer?</label>
          <input id="study-correct-reason" name="reason" type="text" maxlength="200" required />` : ""}
        <div class="study-actions">
          <button type="submit" class="study-button primary"${disabled()}>${isCorrection ? "Save correction" : "Submit rating"}</button>
          ${isCorrection ? `<button type="button" class="study-button quiet" data-act="form-cancel">Cancel</button>` : ""}
        </div>
      </form>`;
  }

  // ``standalone`` leaves out the collapsible box, for a card of its own.
  function exclusionBox(session, standalone = false) {
    // Ids carry the session, because the feedback card and a review card can
    // show an exclusion form for different sessions at the same time.
    const key = `study-ex-${standalone ? "review-" : ""}${session.session_id}`;
    const body = `
        <p class="study-muted">Use this if a technical failure or an unavoidable interruption invalidated the session.
        An excluded session is never scored, and its slot is offered again. This cannot be undone.</p>
        <form data-form="exclude" data-session="${esc(session.session_id)}" class="study-form">
          <label for="${key}-reason">Reason</label>
          <select id="${key}-reason" name="reason">
            ${EXCLUSION_REASONS.map(([value, label]) => `<option value="${esc(value)}">${esc(label)}</option>`).join("")}
          </select>
          <label for="${key}-note">Note (optional)</label>
          <input id="${key}-note" name="note" type="text" maxlength="200" />
          <button type="submit" class="study-button danger"${disabled()}>Exclude session</button>
        </form>`;
    if (standalone) return body;
    return `
      <details class="study-details"${ui.excludeOpen ? " open" : ""}>
        <summary>Exclude this session instead</summary>${body}
      </details>`;
  }

  // Before a block is sealed, its ratings can still be corrected and its
  // sessions excluded, so the choice card offers those controls.
  function reviewSection(block) {
    const rows = block.sessions.map((session) => {
      const controls = [];
      if (session.can_correct) {
        const count = session.feedback.corrections.length;
        controls.push(`<button type="button" class="study-button quiet" data-act="correct" data-session="${esc(session.session_id)}">Correct these answers</button>`);
        if (count) controls.push(`<span class="study-muted">corrected ${esc(count)} time(s)</span>`);
      }
      if (session.can_exclude) {
        controls.push(`<button type="button" class="study-button quiet" data-act="exclude-open" data-session="${
          esc(session.session_id)}">Exclude this session</button>`);
      }
      return `<li>${sessionChip(session)}${controls.join(" ")}</li>`;
    });
    return `<div class="study-review">
      <p class="study-field-label">Before you choose, you can still correct a rating or exclude a session in this block:</p>
      <ul>${rows.join("")}</ul>
    </div>`;
  }

  function choiceCard(blockNumber) {
    const block = findBlock(blockNumber);
    if (!block) return "";
    const options = block.sessions.filter((s) => s.status === "complete").map((s) => `
      <label class="study-choice"><input type="radio" name="chosen" value="${esc(s.session_id)}" />
        <strong>${esc(s.blind_code)}</strong> <span class="study-muted">·</span> ${esc(when(s.started_at))}
        <span class="study-muted">·</span> overall enjoyment ${esc(s.feedback.answers.overall_enjoyment)}</label>`).join("");
    return `
      <div class="study-card">
        <h2>Block ${esc(blockNumber)} is finished: which one would you keep?</h2>
        <p>Of these three sessions, which had the queue behavior you would prefer for everyday use? You are still not
        told which behavior each one used.</p>
        <form data-form="choice" data-block="${esc(blockNumber)}" class="study-form">
          ${options}
          ${reviewSection(block)}
          <p class="study-warning">Recording your choice seals this block: ratings and exclusions in it can no longer
          change.</p>
          <button type="submit" class="study-button primary"${disabled()}>Record my choice</button>
        </form>
      </div>`;
  }

  function revealCard(blockNumber) {
    const block = findBlock(blockNumber);
    if (!block) return "";
    return `
      <div class="study-card">
        <h2>Block ${esc(blockNumber)}: your choice is recorded</h2>
        <p>Your everyday-use choice for this block is <strong>${esc(block.choice.blind_code)}</strong>. Everything in
        this block is now locked, so its three behaviors can be revealed.</p>
        <button type="button" class="study-button primary" data-act="reveal" data-block="${esc(blockNumber)}"${disabled()}>Reveal the behaviors of block ${esc(blockNumber)}</button>
      </div>`;
  }

  function startCard(next) {
    const replacing = next.attempt > 1
      ? ` <span class="study-muted">·</span> attempt ${esc(next.attempt)}, replacing an earlier session in this slot`
      : "";
    return `
      <div class="study-card">
        <h2>Start session ${esc(next.number)}</h2>
        <p class="study-muted">Block ${esc(next.block)} <span class="study-muted">·</span> code ${esc(next.blind_code)}${replacing}</p>
        <p>Starting a session replaces the current queue. First say where and how you are listening.</p>
        <form data-form="start" class="study-form">
          <label for="study-context">What are you doing while listening?</label>
          <input id="study-context" name="context" type="text" maxlength="200" required placeholder="for example: working at my desk" />
          <label for="study-output">How are you listening?</label>
          <select id="study-output" name="output">
            ${OUTPUTS.map(([value, label]) => `<option value="${esc(value)}">${esc(label)}</option>`).join("")}
          </select>
          <label for="study-output-detail">Device or output detail (optional)</label>
          <input id="study-output-detail" name="output_detail" type="text" maxlength="200" />
          <button type="submit" class="study-button primary"${disabled()}>Start session</button>
        </form>
      </div>`;
  }

  function extensionCard() {
    return `
      <div class="study-card">
        <h2>Add the preregistered extension?</h2>
        <p>The six main blocks are finished. The protocol allows one extension of six more sessions, two per behavior,
        in two further blocks. Add it only if the later analysis asks for it.</p>
        <button type="button" class="study-button" data-act="extend"${disabled()}>Add the extension</button>
      </div>`;
  }

  function blocksTable() {
    const rows = view.study.blocks.map((block) => {
      const sessions = block.sessions.length ? block.sessions.map((s) => {
        const behavior = s.revealed
          ? `<span class="study-behavior">${esc(s.algorithm)}</span>`
          : `<span class="study-muted">behavior hidden</span>`;
        // Until the block is sealed, a session that can still be corrected or
        // excluded can be opened for review.
        const review = s.can_correct || s.can_exclude
          ? ` <button type="button" class="study-button quiet" data-act="review" data-session="${esc(s.session_id)}">Review</button>`
          : "";
        return `<div class="study-chip-row">${sessionChip(s)}${behavior}${review}</div>`;
      }).join("") : `<span class="study-muted">not started</span>`;
      const choice = block.choice
        ? `Session ${esc(block.choice.blind_code)}${block.choice.corrections ? ` (corrected ${esc(block.choice.corrections)})` : ""}`
        : block.complete ? "waiting for your choice" : "not yet";
      const state = block.revealed ? "revealed" : block.sealed ? "choice recorded" : "";
      return `<tr><td>${esc(block.block)}</td><td>${sessions}</td><td>${choice}</td><td>${esc(state)}</td></tr>`;
    }).join("");
    return `
      <div class="study-card">
        <h2>Blocks</h2>
        <table class="study-blocks">
          <thead><tr><th>Block</th><th>Sessions</th><th>Everyday-use choice</th><th>State</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  }

  function exportCard() {
    return `
      <div class="study-card">
        <h2>Evidence</h2>
        <p class="study-muted">The package holds the scorecard and the raw recorded evidence, with checksums. It contains
        no audio and no file paths. While sessions are still blinded, their behavior and queue seeds are left out.</p>
        <div class="study-actions">
          <button type="button" class="study-button" data-act="scorecard">${scorecardText == null ? "Show scorecard" : "Hide scorecard"}</button>
          <a class="study-button" href="/api/study/export" download>Download evidence package (.zip)</a>
        </div>
        ${scorecardText == null ? "" : `<pre class="study-scorecard">${esc(scorecardText)}</pre>`}
      </div>`;
  }

  // --- Actions --------------------------------------------------------------------

  function readRating(form) {
    const definition = (ui.questionnaire && ui.questionnaire.data.questionnaire) || {};
    const answers = {};
    for (const q of definition.ratings || []) {
      const picked = form.querySelector(`input[name="${q.key}"]:checked`);
      if (!picked) return { error: `Answer "${QUESTION_LABELS[q.key] || human(q.key)}".` };
      answers[q.key] = Number(picked.value);
    }
    const balance = form.querySelector('input[name="favorite_balance"]:checked');
    if (!balance) return { error: "Answer the favorites question." };
    answers.favorite_balance = Number(balance.value);
    const repeated = form.querySelector('input[name="repeated_too_soon"]:checked');
    if (!repeated) return { error: "Say whether something repeated too soon." };
    answers.repeated_too_soon = repeated.value === "yes";
    const track = form.querySelector('select[name="implicated_track_id"]');
    answers.implicated_track_id = answers.repeated_too_soon && track && track.value ? track.value : null;
    const note = form.querySelector('textarea[name="note"]');
    answers.note = note && note.value.trim() ? note.value.trim() : null;
    return { answers };
  }

  async function submitRating(form, isCorrection) {
    const sessionId = form.dataset.session;
    const read = readRating(form);
    if (read.error) {
      message = { kind: "error", text: read.error };
      render();
      return false;
    }
    if (!isCorrection) {
      return act("/api/study/sessions/feedback", { session_id: sessionId, answers: read.answers },
        "Rating recorded.");
    }
    const reason = form.querySelector('input[name="reason"]');
    if (!reason.value.trim()) {
      message = { kind: "error", text: "Say why you are correcting the answer." };
      render();
      return false;
    }
    return act("/api/study/sessions/feedback/correct",
      { session_id: sessionId, answers: read.answers, reason: reason.value.trim() }, "Correction saved.");
  }

  async function endSession() {
    if (typeof audio !== "undefined" && audio) audio.pause();
    try {
      if (typeof endActiveEncounter === "function") await endActiveEncounter("manual_change");
    } catch (err) {
      // The server closes any open playback when the session ends.
    }
    encounterActive = false;
    await act("/api/study/sessions/end", {}, "Session ended.");
  }

  // --- Events --------------------------------------------------------------------

  root.addEventListener("click", async (event) => {
    const target = event.target.closest("[data-act]");
    if (!target || busy) return;
    const action = target.dataset.act;
    const sessionId = target.dataset.session;
    if (action === "interruption-open") {
      ui.interruptionOpen = true;
      render();
    } else if (action === "form-cancel") {
      ui.interruptionOpen = false;
      ui.correcting = null;
      ui.excluding = null;
      render();
    } else if (action === "end") {
      if (window.confirm("End this session? Playback pauses and you go straight to the rating.")) await endSession();
    } else if (action === "keep") {
      await act("/api/study/sessions/keep", { session_id: sessionId }, "Session kept. You can rate it now.");
    } else if (action === "skip") {
      const text = "Skip the questionnaire? Without a rating this session cannot be scored, so it will be replaced.";
      if (window.confirm(text)) {
        await act("/api/study/sessions/feedback/skip", { session_id: sessionId, reason: "skipped by the listener" },
          "Questionnaire skipped. The session will be replaced.");
      }
    } else if (action === "correct" || action === "review") {
      ui.correcting = sessionId;
      ui.excluding = null;
      await load();
    } else if (action === "exclude-open") {
      ui.excluding = sessionId;
      ui.correcting = null;
      render();
    } else if (action === "reveal") {
      const text = "Reveal the behaviors of this block? Ratings and exclusions in it can no longer change.";
      if (window.confirm(text)) {
        await act("/api/study/blocks/reveal", { block: Number(target.dataset.block) }, "Behaviors revealed.");
      }
    } else if (action === "extend") {
      if (window.confirm("Add the extension? This adds two more blocks, six more sessions.")) {
        await act("/api/study/extend", {}, "Extension added: two more blocks.");
      }
    } else if (action === "scorecard") {
      if (scorecardText == null) {
        const res = await request("/api/study/scorecard");
        scorecardText = res.ok ? res.data.markdown : "The scorecard could not be loaded.";
      } else {
        scorecardText = null;
      }
      render();
    }
  });

  root.addEventListener("submit", async (event) => {
    const form = event.target;
    const kind = form && form.dataset ? form.dataset.form : "";
    if (!kind) return;
    event.preventDefault();
    if (busy) return;
    const data = Object.fromEntries(new FormData(form).entries());
    if (kind === "setup") {
      await act("/api/study/preregister", { pool_id: data.pool_id },
        "Study set up. Start the first session when you are ready.");
    } else if (kind === "start") {
      await act("/api/study/sessions/start",
        { context: data.context, output: data.output, output_detail: data.output_detail },
        "Session started. Listen in the Now Playing tab.");
    } else if (kind === "interruption") {
      await act("/api/study/sessions/interruption", { kind: data.kind, note: data.note },
        "Interruption recorded.");
    } else if (kind === "rate") {
      await submitRating(form, false);
    } else if (kind === "correct") {
      await submitRating(form, true);
    } else if (kind === "exclude") {
      const text = "Exclude this session? It will never be scored and its slot will be offered again. This cannot be undone.";
      if (window.confirm(text)) {
        await act("/api/study/sessions/exclude",
          { session_id: form.dataset.session, reason: data.reason, note: data.note },
          "Session excluded. Its slot will be offered again.");
      }
    } else if (kind === "choice") {
      const picked = form.querySelector('input[name="chosen"]:checked');
      if (!picked) {
        message = { kind: "error", text: "Choose one of the three sessions." };
        render();
        return;
      }
      await act("/api/study/blocks/choice", { block: Number(form.dataset.block), chosen_session_id: picked.value },
        "Choice recorded. You can now reveal this block.");
    }
  });

  // "Yes" to a too-soon repeat offers the tracks heard in the session.
  root.addEventListener("change", (event) => {
    if (event.target.name !== "repeated_too_soon") return;
    const wrap = event.target.closest("form").querySelector("[data-track-wrap]");
    if (wrap) wrap.hidden = event.target.value !== "yes";
  });

  // An open exclusion box holds unsent input, so the auto-refresh must wait.
  root.addEventListener("toggle", (event) => {
    if (event.target.matches("details.study-details")) ui.excludeOpen = event.target.open;
  }, true);

  // --- Init ----------------------------------------------------------------------

  (async () => {
    await load();
    syncPlayerControls();
    // A direct link such as /#study opens on this tab.
    if (window.location.hash === "#study") {
      const tab = document.querySelector('#nav button[data-view="study"]');
      if (tab) tab.click();
    }
  })();
})();
