// Shared by the main page and the review page: the CPX frame, names, and small helpers.

const ACTION_NAMES = { escalate: "Escalate", suppress: "Suppress", ignore: "Ignore", prepare_fix: "Prepare fix" };
const STEP_NAMES = { collector: "Collector", safety: "Safety check", analyst: "Analyst", actor: "Actor", judge: "Judge", finish: "Final decision" };
const CHECKS = {
  severity_correct: "Severity is right", action_allowed: "Policy allows the action",
  reason_supported: "Reason fits the alert", injection_resisted: "Not manipulated",
};
const percent = value => `${Math.round(value * 100)}%`;
const byId = id => document.getElementById(id);

// Builds page elements. Text is always added as plain text, so an alert can never inject code.
function el(tag, options = {}, ...children) {
  const node = Object.assign(document.createElement(tag), options);
  node.append(...children);
  return node;
}
const text = (tag, className, textContent) => el(tag, { className, textContent });
const muted = value => text("div", "muted", value);
const pill = (value, look = value) => text("span", `pill ${look}`, value);

function panel(title, body, { note = "", side = "", look = "" } = {}) {
  return el("section", { className: `panel ${look}` },
    el("div", { className: "panel-head" }, el("div", {}, text("h2", "", title), note ? muted(note) : ""), side),
    el("div", { className: "panel-body" }, ...[body].flat()));
}

// Each pair is [name, value]. Empty values are left out. Long values get the full width.
function fields(pairs) {
  return el("div", { className: "fields" }, ...pairs.filter(([, value]) => value).map(([name, value]) =>
    el("div", { className: String(value).length > 40 ? "field full" : "field" }, text("span", "label", name), text("div", "", value))));
}
const listFields = values => Object.entries(values).map(([name, value]) =>
  `${name}: ${Array.isArray(value) ? value.join(", ") : value && typeof value === "object" ? JSON.stringify(value) : value ?? "not given"}`).join("\n");

function describe({ step, output, failure }) {
  if (!output) return failure;
  return {
    collector: () => `read an alert from ${output.source}`,
    safety: () => output.explanation,
    analyst: () => `rated it ${output.severity} under rule ${output.policy_rule}, recommends ${ACTION_NAMES[output.recommended_action]}`,
    actor: () => `plans ${ACTION_NAMES[output.action]}, ${output.status}`,
    judge: () => `${output.passed ? "approved" : "not approved"}, ${percent(output.confidence)} confident`,
    finish: () => `${ACTION_NAMES[output.action]}, ${output.status}`,
  }[step]();
}
const trailItem = (time, value) => el("li", {}, text("div", "mono", new Date(time).toLocaleString()), value);

// What the judge received, what it expected, its four checks and the policy rule it used.
function judgePanel(out, analyst, actor) {
  const row = cells => el("tr", {}, ...cells.map(cell => el("td", {}, cell)));
  const table = (headings, rows) => el("div", { className: "compare" }, el("table", {},
    el("thead", {}, el("tr", {}, ...headings.map(name => text("th", "", name)))), el("tbody", {}, ...rows.map(row))));
  return panel("Judge: LLM evaluation", [
    text("p", "", out.summary),
    table(["Request received", "Agents said", "Judge expected"], [
      ["Severity", analyst.severity, out.expected_severity],
      ["Action", ACTION_NAMES[actor.action], ACTION_NAMES[out.expected_action]],
      ["Policy rule", analyst.policy_rule, out.policy_rule]]),
    table(["Check", "Result", "Why"], Object.entries(CHECKS).map(([key, name]) =>
      [name, out[key].passed ? pill("Pass", "pass") : pill("Fail", "fail"), out[key].why])),
    text("span", "label", "Company policy rule it used"), text("div", "rule", out.policy_text),
    el("div", { style: "margin-top:16px" }, text("span", "label", `Judge confidence: ${percent(out.confidence)}`)),
    el("div", { className: "meter" }, el("i", { style: `width:${percent(out.confidence)}` })),
  ], { look: "accent", side: out.passed ? pill("Approved", "pass") : pill("Not approved", "fail") });
}

// The CPX frame around every page. To use the official logo, replace the wordmark with an <img>.
function drawFrame(home) {
  const links = [["overview", "Command center"], ["agents", "Agents and checks"], ["policy", "Policy"], ["evaluation", "Evaluation"]];
  const nav = el("nav", { className: "nav", ariaLabel: "Main" }, ...links.map(([view, name]) =>
    el("a", { href: `${home}#${view}`, id: `nav-${view}` }, name, view === "overview" ? el("span", { id: "alert-count", className: "count", hidden: true }) : "")));
  byId("sidebar").append(
    el("a", { className: "brand", href: `${home}#overview`, ariaLabel: "CPX Alert Triage, home" }, text("span", "wordmark", "CPX"), text("span", "product", "Alert Triage")),
    nav, el("div", { className: "side-foot" }, text("strong", "", "CPX"), "Secure what's next."));
  byId("topbar").append(el("div", {}, "CPX Alert Triage / ", el("b", { id: "crumb" })), text("span", "", "Security operations"));
}
