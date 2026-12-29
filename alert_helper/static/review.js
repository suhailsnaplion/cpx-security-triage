// The page behind a review link: one alert, the human decision and the chat.

async function post(path, body) {
  const response = await fetch(`/api${location.pathname}/${path}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof answer.detail === "string" ? answer.detail : "Something went wrong. Please try again.");
  return answer;
}

function button(label, onclick, look = "") {
  return el("button", { type: "button", className: `btn ${look}`, textContent: label, onclick });
}
const addTrail = value => byId("trail").append(trailItem(Date.now(), value));

function decisionBox(review, hasFix) {
  const past = review.events.filter(event => event.event.startsWith("Human"));
  const status = el("p", { role: "status", textContent: past.at(-1)?.event || "" });
  status.style.marginTop = "12px";
  const choose = decision => async () => {
    try {
      const { event } = await post("decision", { decision });
      status.className = "good";
      status.textContent = event;
      addTrail(event);
    } catch (error) { status.className = "bad"; status.textContent = error.message; }
  };
  return panel("Your decision", [
    el("div", { className: "buttons", style: "margin-top:0" },
      hasFix ? button("Approve suggested fix", choose("approve_fix"), "primary") : "",
      button("Mark as false alarm", choose("false_alarm")), button("Escalate further", choose("escalate_further"))),
    status], { note: "Recorded in the audit trail. No system is changed.", look: "accent" });
}

function chatBox(review) {
  const messages = el("div", { id: "messages", ariaLive: "polite" });
  const add = (role, value, verdict) => {
    const message = text("div", `bubble ${role}`, value);
    if (verdict) message.append(muted(verdict.passed ? `Checked by the judge: passed, ${percent(verdict.confidence)} confident`
      : "The judge did not approve the first answer, so it was held back"));
    messages.append(message);
    messages.scrollTop = messages.scrollHeight;
    return message;
  };
  review.messages.forEach(message => add(message.role, message.content));

  const input = el("input", { className: "text-input", maxLength: 500, required: true, placeholder: "Ask about this alert", ariaLabel: "Your question" });
  const send = el("button", { className: "btn primary", textContent: "Ask" });
  const form = el("form", {}, input, send);
  const suggestions = el("div", { className: "buttons", style: "margin-top:0" });
  const ask = async question => {
    const controls = [input, send, ...suggestions.children];
    controls.forEach(control => control.disabled = true);
    add("user", question);
    const thinking = add("assistant", "Thinking…");
    try {
      const { text: reply, verdict } = await post("chat", { text: question });
      thinking.remove();
      add("assistant", reply, verdict);
      addTrail("Chat question answered");
      input.value = "";
    } catch (error) { thinking.className = "bubble bad"; thinking.textContent = error.message; }
    controls.forEach(control => control.disabled = false);
    input.focus({ preventScroll: true });
  };
  ["What happened?", "Why this rating?", "How do I investigate it?", "How do I fix it, step by step?"].forEach(question =>
    suggestions.append(button(question, () => ask(question), "small")));
  form.onsubmit = event => { event.preventDefault(); if (input.value.trim()) ask(input.value.trim()); };
  return panel("Ask about this alert", [suggestions, messages, form],
    { note: "Answers only about this alert, and can't change anything. The judge checks some of the answers." });
}

function draw(review) {
  const steps = review.decision.steps;
  const { collector: alert, analyst, actor, judge, finish } = Object.fromEntries(steps.map(step => [step.step, step.output]));
  const trail = el("ol", { id: "trail", className: "trail" },
    ...steps.map(step => trailItem(step.time, `${STEP_NAMES[step.step]}: ${describe(step)}`)),
    ...review.events.map(event => trailItem(event.created_at, event.event)));

  const evidence = alert
    ? [["Asset", alert.asset], ["Source", alert.source], ["Time", alert.time || "not given"], ["Alert text", alert.raw_text], ["Other details", listFields(alert.extracted)]]
    : [["Source", review.raw.source], ["Details", listFields(review.raw.payload)]];
  const main = el("div", {},
    panel("Alert evidence", fields(evidence)),
    analyst ? panel("Why it was rated this way", fields([["Severity", analyst.severity], ["Policy rule and confidence", `${analyst.policy_rule}, ${percent(analyst.confidence)}`],
      ["Facts", analyst.reason_facts], ["Policy", analyst.reason_policy]])) : "",
    panel("What to do", fields([["Why a human is needed", finish.explanation], ["Next step", actor?.next_step], ["Suggested fix (not applied)", actor?.suggested_fix]])),
    judge ? judgePanel(judge, analyst, actor) : "",
    panel("Audit trail", trail));
  const side = el("aside", { className: "side" }, decisionBox(review, Boolean(actor?.suggested_fix)), chatBox(review));
  byId("main").replaceChildren(
    el("div", { className: "page-head" }, el("div", {}, text("span", "label", `Alert ${review.alert_id}`), text("h1", "", review.title),
      text("p", "", `${ACTION_NAMES[finish.action]}, ${finish.status}`)), pill(`${review.severity} severity`, review.severity)),
    el("div", { className: "columns" }, main, side));
}

drawFrame("/");
byId("crumb").textContent = "Review alert";
fetch(`/api${location.pathname}`).then(async response => {
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail);
  draw(body);
}).catch(error => byId("main").replaceChildren(text("h1", "", "This alert can't be shown"), text("p", "", error.message)));
