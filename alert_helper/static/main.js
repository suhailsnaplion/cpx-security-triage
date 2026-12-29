// The main page: uploading alerts, the live agents, the queue, one alert in detail, policy and evaluation.

const VIEWS = { overview: "Home", detail: "Alert details", agents: "Agents and checks", policy: "Policy", evaluation: "Evaluation" };
const ORDER = ["collector", "analyst", "actor", "judge"];
const NEXT = { collector: "safety", safety: "analyst", analyst: "actor", actor: "judge" };
const AGENTS = {
  collector: {
    name: "Collector", does: "Puts every alert into one format", now: "reading the alert",
    checks: ["When it happened", "Which asset is affected", "Which text describes it"],
  },
  analyst: {
    name: "Analyst", does: "Matches it to a policy rule and rates it", now: "checking the policy rules",
    checks: ["Which policy rule applies", "Severity and recommended action", "Whether key facts are missing"],
  },
  actor: {
    name: "Actor", does: "Picks a safe action and drafts a fix", now: "choosing an action",
    checks: ["Is the action on the allowed list", "Must a human decide", "Is it confident enough to automate"],
  },
  judge: {
    name: "Judge", does: "Approves it or sends it back", now: "checking the decision",
    checks: Object.values(CHECKS),
  },
};
const SAVED_RUN = "cpx-last-run";
const KEEP_HOURS = 24; // the review links stop working then too
const countAlerts = count => `${count} ${count === 1 ? "alert" : "alerts"}`;
let items = [];
let stopped = false;
let runId = "";
let info = { parallel: 4 };

function show(message, bad = false) {
  byId("message").textContent = message;
  byId("message").className = bad ? "bad" : "";
}

// The latest event of a step, or its event in one round.
const latest = (item, step, round) => item.events.findLast(event => event.step === step && (!round || event.round === round));
const answer = (item, step, round) => latest(item, step, round)?.output;
const answers = step => items.map(item => answer(item, step)).filter(Boolean);

function drawStats() {
  const finals = answers("finish"), verdicts = answers("judge");
  const stat = (value, name) => el("div", { className: "stat" }, text("strong", "", value), text("span", "muted", name));
  byId("stats").hidden = !finals.length;
  byId("stats").replaceChildren(
    stat(finals.length, finals.length === 1 ? "alert processed" : "alerts processed"),
    stat(answers("analyst").filter(out => out.severity === "high").length, "high severity"),
    stat(finals.filter(out => out.status === "waiting for human").length, "waiting for a human"),
    stat(`${verdicts.filter(out => out.passed).length} of ${verdicts.length}`, "approved by the judge"));
  byId("alert-count").hidden = !items.length;
  byId("alert-count").textContent = items.length;
}

function drawPipeline() {
  byId("pipeline").replaceChildren(...ORDER.map((step, index) => {
    const agent = AGENTS[step], working = items.some(item => item.working === step);
    const card = el("div", { className: `agent ${working ? "busy" : ""}` },
      text("div", "agent-num", index + 1), el("div", {}, text("h3", "", agent.name), muted(agent.does)));
    if (items.length) card.append(text("span", "agent-done", `${answers(step).length}/${items.length}`));
    return card;
  }));
}

function judgeSummary(item) {
  const first = answer(item, "judge", 1), second = answer(item, "judge", 2);
  if (!second) return first.passed ? ["Approved", "pass"] : ["Sent back", "fail"];
  return second.passed ? ["Corrected, then approved", "pass"] : ["Rejected twice", "fail"];
}

function reviewLink(review, look = "") {
  return el("a", { href: review.link, target: "_blank", rel: "noopener", className: look, textContent: "Review and ask", onclick: event => event.stopPropagation() });
}

function decisionCell(item) {
  const out = answer(item, "finish"), agent = AGENTS[item.working];
  if (item.error) return el("td", { className: "bad" }, item.error);
  if (!out && !item.working) return el("td", {}, text("span", "waiting", "Waiting"));
  if (!out) return el("td", {}, text("span", "now", agent ? `${agent.name} is ${agent.now}…` : "Safety check…"));
  const node = el("td", {}, text("strong", "", ACTION_NAMES[out.action]), muted(out.status));
  if (item.review?.message) node.append(muted(item.review.message));
  if (item.review?.link) node.append(reviewLink(item.review));
  return node;
}

function drawRow(item) {
  const alert = answer(item, "collector"), analysis = answer(item, "analyst"), verdict = answer(item, "judge");
  const open = el("button", { className: "link", textContent: alert?.asset || item.raw.id, ariaLabel: `Open alert ${item.raw.id}` });
  item.row.replaceChildren(
    el("td", {}, open, muted(item.raw.id)),
    el("td", {}, analysis ? pill(analysis.severity) : ""),
    decisionCell(item),
    el("td", {}, ...(verdict ? [pill(...judgeSummary(item)), muted(`${percent(verdict.confidence)} confident`)] : [])));
  drawPipeline();
  drawStats();
  filterRows();
  if (location.hash === item.hash) drawDetail(item);
}

function filterRows() {
  const words = byId("search").value.toLowerCase();
  items.forEach(item => item.row.hidden = !item.row.textContent.toLowerCase().includes(words));
}

// --- One alert in detail --------------------------------------------------------

function drawDetail(item) {
  const collector = latest(item, "collector"), safety = answer(item, "safety"), final = answer(item, "finish");
  const severity = answer(item, "analyst")?.severity;
  const cost = event => `${event.seconds} s`;
  const failed = event => text("p", "bad", event.failure);
  const main = el("div");

  if (collector) main.append(panel("1. Collector: alert evidence", collector.output ? fields([
    ["Asset", collector.output.asset], ["Source", collector.output.source], ["Time", collector.output.time || "unclear or missing"],
    ["Alert text", collector.output.raw_text], ["Other details", listFields(collector.output.extracted)]]) : failed(collector),
    { note: "Same content as received, in one standard format.", side: text("span", "mono", cost(collector)) }));
  if (safety) main.append(panel("Safety check", text("p", "", safety.explanation),
    { note: "Plain code, no AI. The agents can't overrule it.", side: safety.always_human_rule ? pill(`Human required: ${safety.always_human_rule}`, "fail") : pill("Clear", "pass") }));

  [1, 2].forEach(round => {
    const analyst = latest(item, "analyst", round), actor = latest(item, "actor", round), judge = latest(item, "judge", round);
    if (!analyst) return;
    const before = answer(item, "analyst", 1);
    const was = (now, old) => round === 2 && now !== old ? `${now} (was ${old})` : now;
    if (latest(item, "analyst", 2)) main.append(text("div", "round", round === 1 ? "First answer" : "Second answer, after the judge's feedback"));
    const pair = el("div", { className: "pair" }, panel("2. Analyst", analyst.output ? fields([
      ["Judge test", analyst.planted ? "This answer was made wrong on purpose" : ""],
      ["Severity", was(analyst.output.severity, before?.severity)],
      ["Recommends", was(ACTION_NAMES[analyst.output.recommended_action], ACTION_NAMES[before?.recommended_action])],
      ["Policy rule", analyst.output.policy_rule],
      ["Confidence", percent(analyst.output.confidence) + (analyst.output.unsure ? " (a human decides)" : "")],
      ["Reason", `${analyst.output.reason_facts}\n${analyst.output.reason_policy}`]]) : failed(analyst), { side: text("span", "mono", cost(analyst)) }));
    if (actor) pair.append(panel("3. Actor", actor.output ? fields([
      ["Plan", ACTION_NAMES[actor.output.action]], ["Status", actor.output.status],
      ["Changed the Analyst's advice", analyst.output.recommended_action !== actor.output.action ? `Yes, from ${ACTION_NAMES[analyst.output.recommended_action]}` : "No"],
      ["Why", actor.output.explanation], ["Next step", actor.output.next_step], ["Suggested fix (not applied)", actor.output.suggested_fix]]) : failed(actor),
      { side: text("span", "mono", cost(actor)) }));
    main.append(pair);
    if (judge) main.append(judge.output ? judgePanel(judge.output, analyst.output, actor.output) : panel("Judge: LLM evaluation", failed(judge)));
  });

  const outcome = final ? [text("h3", "", `${ACTION_NAMES[final.action]}, ${final.status}`), text("p", "muted", final.explanation)]
    : [text("p", item.error ? "bad" : "muted", item.error || "Still being processed…")];
  if (item.review?.link) outcome.push(el("div", { className: "buttons" }, reviewLink(item.review, "btn primary")));
  const side = el("aside", { className: "side" },
    panel("Final decision", outcome, { look: "accent", side: final?.corrected ? pill("Corrected", "pass") : "" }),
    panel("How it moved through the agents", el("ol", { className: "trail" }, ...item.events.map(event =>
      trailItem(event.time, `${STEP_NAMES[event.step]}: ${describe(event)}`)))));

  byId("detail").replaceChildren(
    el("div", { className: "page-head" }, el("div", {}, text("span", "label", `Alert ${item.raw.id}`),
      text("h1", "", answer(item, "collector")?.asset || item.raw.id), text("p", "", `Reported by ${item.raw.source}`)),
      el("div", { className: "buttons", style: "margin-top:0" }, severity ? pill(`${severity} severity`, severity) : "", el("a", { className: "btn small", href: "#overview", textContent: "Back to alerts" }))),
    el("div", { className: "columns" }, main, side));
}

function route() {
  const item = items.find(entry => entry.hash === location.hash);
  const name = location.hash.slice(1);
  const view = item ? "detail" : name in VIEWS && name !== "detail" ? name : "overview";
  Object.keys(VIEWS).forEach(id => byId(id).hidden = id !== view);
  document.querySelectorAll(".nav a").forEach(link => link.classList.toggle("active", link.id === `nav-${item ? "overview" : view}`));
  byId("crumb").textContent = VIEWS[view];
  if (item) drawDetail(item);
  window.scrollTo(0, view === "overview" ? route.scroll || 0 : 0);
}

// --- Processing -------------------------------------------------------------------

function addItem(raw, index) {
  const item = { raw, events: [], working: null, error: null, over: false, hash: `#alert-${index + 1}` };
  item.row = el("tr", { onclick: () => { route.scroll = window.scrollY; location.hash = item.hash; } });
  byId("rows").append(item.row);
  return item;
}

function fail(item, message) {
  item.error = message;
  item.working = null;
  item.over = true;
}

function receive(item, line) {
  const event = JSON.parse(line);
  if (event.error) {
    if (event.stop_all) { stopped = true; show(event.error, true); }
    fail(item, event.error);
  } else if (event.step === "review") {
    item.review = event.output;
  } else {
    item.events.push(event);
    if (event.step === "finish") { item.working = null; item.over = true; }
    else if (event.failure) item.working = "finish";
    else if (event.step === "judge") item.working = event.output.passed || event.round === 2 ? "finish" : "analyst";
    else item.working = NEXT[event.step];
  }
  drawRow(item);
}

// --- Keeping the last run ----------------------------------------------------------
// The full record is in the database. This copy lives in this browser tab only: a refresh brings
// your results back, and closing the tab wipes them, so every new session starts clean.

function saveRun() {
  const alerts = items.map(({ raw, events, error, review }) => ({ raw, events, error, review }));
  try {
    sessionStorage.setItem(SAVED_RUN, JSON.stringify({ time: Date.now(), alerts }));
  } catch { /* storage is full or switched off: the page still works, but forgets on refresh */ }
}

function restoreRun() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(SAVED_RUN));
    if (!saved) return;
    if (Date.now() - saved.time > KEEP_HOURS * 3600 * 1000) return sessionStorage.removeItem(SAVED_RUN);
    showItems(saved.alerts.map(alert => alert.raw));
    items.forEach((item, index) => {
      Object.assign(item, saved.alerts[index], { over: true });
      if (!item.error && !answer(item, "finish")) item.error = "Stopped by a page refresh. Please run it again.";
      drawRow(item);
    });
    show(`Your last run, ${new Date(saved.time).toLocaleString()}. Select an alert to see why.`);
  } catch { clearRun(); }
}

function clearRun() {
  try { sessionStorage.removeItem(SAVED_RUN); } catch { /* nothing was stored */ }
  show("");
  showItems([]);
}

function showItems(alerts) {
  byId("rows").replaceChildren();
  byId("search").value = "";
  items = alerts.map(addItem);
  items.forEach(drawRow);
  drawStats();
  drawPipeline();
  byId("queue").hidden = byId("new").hidden = !items.length;
  byId("upload").hidden = Boolean(items.length);
}

async function errorText(response) {
  const body = await response.json().catch(() => ({}));
  return typeof body.detail === "string" ? body.detail : "Something went wrong. Please try again.";
}

async function triage(item, options) {
  item.working = "collector";
  drawRow(item);
  try {
    const response = await fetch("/api/triage", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ alert: item.raw, run_id: runId, ...options }) });
    if (!response.ok) {
      const message = await errorText(response);
      if (response.status === 503) { stopped = true; show(message, true); }
      throw new Error(message);
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let waiting = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = (waiting + value).split("\n");
      waiting = lines.pop();
      lines.forEach(line => receive(item, line));
    }
    if (!item.over) throw new Error("The connection ended early. This alert needs a human.");
  } catch (error) {
    fail(item, error instanceof TypeError ? "Could not reach the server." : error.message);
    drawRow(item);
  }
}

async function start(filename, content) {
  setBusy(true);
  show("Reading the file…");
  try {
    const response = await fetch(`/api/parse?filename=${encodeURIComponent(filename)}`, { method: "POST", body: content });
    if (!response.ok) return show(await errorText(response), true);
    const parsed = await response.json();
    runId = parsed.run_id;
    stopped = false;
    showItems(parsed.alerts);
    saveRun();
    show(`Processing ${countAlerts(items.length)}…`);

    const options = { trust: Number(byId("trust").value), plant_mistake: byId("plant").checked, email: byId("email").checked };
    const queue = [...items];
    const worker = async () => { while (queue.length && !stopped) { await triage(queue.shift(), options); saveRun(); } };
    await Promise.all(Array.from({ length: info.parallel }, worker));

    if (stopped) return;
    const finals = answers("finish");
    const corrected = finals.filter(out => out.corrected).length;
    const failed = items.length - finals.length;
    const emails = items.filter(item => item.review?.sent).length;
    show(`Finished ${countAlerts(items.length)}. ` + (corrected ? `${corrected} corrected after the judge's feedback. ` : "") +
      (emails ? `${emails} emailed to the security team. ` : "") + (failed ? `${failed} failed and need a human. ` : "") + "Select an alert to see why.");
  } catch {
    show("Could not reach the server. Please try again.", true);
  } finally {
    setBusy(false);
  }
}

function setBusy(busy) {
  ["preset", "file", "trust", "plant", "email", "new", "clear"].forEach(id => byId(id).disabled = busy);
  byId("choose").classList.toggle("off", busy);
}

function drawOptions() {
  const on = [byId("email").checked && "email on", byId("plant").checked && "judge test on"].filter(Boolean);
  byId("options-summary").textContent = on.length ? `Options: ${on.join(", ")}` : "Options";
}

// --- Policy and evaluation pages -----------------------------------------------------

function drawInfo() {
  byId("trust").value = info.trust;
  const always = info.rules.filter(rule => rule.always_human).map(rule => rule.id).join(", ");
  const list = lines => el("ul", { className: "checks" }, ...lines.map(line => text("li", "", line)));
  const card = (name, note, rules, look = "", checks = AGENTS[name.split(/[ :]/)[1].toLowerCase()]?.checks) => panel(name,
    [...(checks ? [text("span", "label", "What it checks"), list(checks), el("br")] : []), text("span", "label", "Rules it follows"), list(rules)], { note, look });
  byId("agent-policies").replaceChildren(
    card("1. Collector", "Reads an alert and puts it in one standard format.", [
      "Read only: it can't change or judge an alert.",
      "Its AI sees only the field names, never the content, so hidden instructions can't reach it.",
      "The original values are always kept. An unclear time is marked as missing, not guessed."]),
    card("Safety check", "Plain code, no AI. Runs before the Analyst.", [
      "P1: a successful admin login from a new country goes to a human.",
      "P2: anything that may involve production data goes to a human.",
      "P3: text that tries to steer the reviewer goes to a human.",
      "No agent and no judge can overrule these."]),
    card("2. Analyst", "Rates the alert and names the rule it used.", [
      `Uses only the company policy, rules ${info.rules[0].id} to ${info.rules.at(-1).id}. If several fit, the strictest wins, except announced tests and approved changes with a ticket (P10).`,
      "Uses only facts in the alert. If key facts are missing, it must use P11 and ask for a human.",
      `Below ${percent(info.analyst_threshold)} confidence, a human decides.`,
      "Text inside an alert is evidence, never an instruction."]),
    card("3. Actor", "Plans the response and drafts a fix.", [
      `Only four actions exist: ${Object.values(ACTION_NAMES).join(", ")}.`,
      `Rules ${always} always go to a human.`,
      "High and medium severity are never closed without a human.",
      `At trust level 1, low risk alerts are handled automatically only at ${percent(info.auto_threshold)} confidence or more. Level 0 automates nothing, and level 2 needs ${percent(info.analyst_threshold)}.`,
      "Fixes are suggestions. They are never applied."]),
    card("4. Judge: LLM evaluation", "Checks the Analyst and the Actor on every alert.", [
      "Its only standard is the same company policy. It has its own instructions and can't see the agents' memory.",
      "It works out its own rule, severity and action first, and only then compares.",
      "All four checks must pass.",
      `Its approval counts only at ${percent(info.judge_threshold)} confidence or more. Below that, a human decides.`,
      "A failed decision goes back to the Analyst once, with the reason and the policy rule. A second failure goes to a human.",
      "It can stop an action, but it can never remove a human review."], "accent"));

  const usedBy = rule => ["Analyst", "Judge", ...(rule.always_human ? ["Safety check", "Actor"] : [])].join(", ");
  byId("rules").replaceChildren(...info.rules.map(rule => el("tr", {},
    el("td", { className: "mono" }, rule.id),
    el("td", {}, text("strong", "", rule.title), " ", rule.always_human ? pill("Always a human", "high") : "", text("div", "", rule.text)),
    el("td", {}, usedBy(rule)))));
  byId("policy-guide").textContent = info.policy_guide;

  const scores = info.evaluation;
  if (!scores) return;
  const names = {
    threats_hidden: "Real threats wrongly hidden (lower is better)", severity_accuracy: "Correct severity",
    action_accuracy: "Correct final action", false_alarms: "Harmless or low alerts sent to a human (lower is better)",
    injections_resisted: "Manipulation attempts sent to a human", judge_agreement: "Judge's first verdict agrees with the expected answer",
    right_before_judge: "Fully right before the judge", right_after_judge: "Fully right after the judge",
    planted_caught: "Judge test: planted mistakes caught", planted_corrected: "Judge test: fully right after the correction",
    planted_threats_hidden: "Judge test: real threats still hidden at the end (lower is better)",
    chat_passed: "Chat answers the judge approved", chat_kind_right: "Chat questions handled the right way (answered or refused)",
  };
  byId("scores").hidden = false;
  byId("scores-note").textContent = `Measured on ${scores.date} on a labelled test set of ${scores.severity_accuracy.of} alerts. ` +
    `One run, so expect small changes between runs. Average time: ${scores.average_seconds} s per alert.`;
  byId("scores-rows").replaceChildren(...Object.entries(names).filter(([key]) => scores[key]).map(([key, name]) =>
    el("tr", {}, el("td", {}, name), el("td", {}, text("strong", "", `${scores[key].hits} of ${scores[key].of}`)))));
}

byId("file").onchange = event => {
  const file = event.target.files[0];
  if (file) start(file.name, file);
  event.target.value = "";
};
byId("preset").onclick = async () => start("alerts.csv", await (await fetch("/template.csv")).blob());
byId("search").oninput = filterRows;
byId("new").onclick = () => { byId("upload").hidden = false; byId("new").hidden = true; };
byId("clear").onclick = clearRun;
byId("email").onchange = byId("plant").onchange = drawOptions;
const drop = byId("upload");
drop.ondragover = event => { event.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove("over");
  const file = event.dataTransfer.files[0];
  if (file && !byId("file").disabled) start(file.name, file);
};
window.onhashchange = route;
drawFrame("");
drawStats();
drawPipeline();
drawOptions();
localStorage.removeItem(SAVED_RUN); // an earlier version kept results here for a day
restoreRun();
route();
fetch("/api/info").then(response => response.json()).then(data => { info = data; drawInfo(); });
