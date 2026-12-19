"use strict";
const byId = (id) => document.getElementById(id);
let selected = null;
let queue = [];
const transitions = {
  open: ["in_progress", "escalated", "resolved"],
  in_progress: ["escalated", "resolved"],
  escalated: ["in_progress", "resolved"],
  resolved: ["open"]
};
const label = (value) => value.replaceAll("_", " ").replace(/^./, (char) => char.toUpperCase());
const date = (value) => new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
function make(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
async function request(path, data) {
  const response = await fetch(path, data === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed");
  return result;
}
function notice(text, error = false) {
  byId("notice").textContent = text;
  byId("notice").style.color = error ? "#a32f2a" : "";
}
function tag(value, prefix) {
  return make("span", label(value), "tag " + prefix + "-" + value.toLowerCase());
}
function renderQueue() {
  const filter = byId("filter").value;
  const rows = queue.filter(t => filter === "all" || filter === t.status);
  byId("tickets").replaceChildren();
  byId("empty").hidden = rows.length > 0;
  for (const ticket of rows) {
    const row = make("tr", undefined, ticket.id === selected ? "selected" : "");
    const summary = make("td");
    const button = make("button", ticket.title);
    button.type = "button";
    button.addEventListener("click", () => select(ticket.id).catch(showError));
    summary.append(button, make("small", "#" + ticket.id + " · " + label(ticket.category)));
    const priority = make("td"), status = make("td"), due = make("td", date(ticket.due_at));
    priority.append(tag(ticket.priority, "p"));
    status.append(tag(ticket.status, "s"));
    row.append(summary, priority, status, due);
    byId("tickets").append(row);
  }
}
function displayTicket(ticket) {
  selected = ticket.id;
  byId("detail-body").hidden = false;
  byId("detail").children[1].hidden = true;
  byId("ticket-ref").textContent = "Ticket #" + ticket.id;
  byId("ticket-title").textContent = ticket.title;
  byId("ticket-description").textContent = ticket.description;
  byId("ticket-meta").replaceChildren(tag(ticket.priority, "p"), tag(ticket.status, "s"), tag(ticket.category, "c"));
  const s = ticket.suggestion;
  byId("suggestion-summary").textContent = s.summary;
  byId("suggestion-steps").replaceChildren(...s.steps.map(step => make("li", step)));
  byId("suggestion-escalation").textContent = s.escalation;
  byId("suggestion-sources").replaceChildren(...s.sources.map(source => {
    const element = make("span", source.id);
    element.title = source.title + " · overlap score " + source.score;
    return element;
  }));
  byId("rating").textContent = ticket.feedback === null ? "Not yet rated." : "Your latest rating: " + (ticket.feedback ? "helpful" : "not helpful");
  byId("status").replaceChildren(...transitions[ticket.status].map(value => {
    const element = make("option", label(value));
    element.value = value; return element;
  }));
  byId("history").replaceChildren(...ticket.history.map(item => {
    const li = make("li", item.detail);
    li.append(make("small", date(item.at) + " · " + label(item.event)));
    return li;
  }));
  renderQueue();
}
async function select(id) {
  const ticket = await request("/api/tickets/" + id);
  displayTicket(ticket);
}
async function refresh() {
  const [tickets, stats] = await Promise.all([request("/api/tickets"), request("/api/stats")]);
  queue = tickets;
  for (const key of ["active", "escalated", "overdue"]) byId(key).textContent = stats[key];
  byId("resolved-sla").textContent = stats.resolved ? stats.resolved_within_sla + "/" + stats.resolved : "—";
  byId("feedback").textContent = stats.feedback_total ? "Helpful ratings: " + stats.feedback_helpful + "/" + stats.feedback_total : "No assistant feedback yet";
  renderQueue();
}
async function showKnowledge() {
  const articles = await request("/api/kb");
  for (const article of articles) {
    const entry = make("details");
    const steps = make("ol");
    steps.append(...article.steps.map(step => make("li", step)));
    entry.append(make("summary", article.id + " · " + article.title), steps, make("p", article.escalation));
    byId("articles").append(entry);
  }
}
const showError = (error) => notice(error.message, true);
byId("filter").addEventListener("change", renderQueue);
byId("refresh").addEventListener("click", () => refresh().then(() => selected !== null && select(selected)).then(() => notice("Queue refreshed.")).catch(showError));
byId("create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  try {
    const ticket = await request("/api/tickets", {title: byId("title").value, description: byId("description").value, impact: byId("impact").value});
    form.reset();
    await refresh();
    displayTicket(ticket);
    notice("Ticket #" + ticket.id + " created.");
    byId("detail").scrollIntoView({block: "start", behavior: "smooth"});
  } catch (error) { showError(error); }
});
byId("status-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (selected === null) return;
  try {
    const ticket = await request("/api/tickets/" + selected + "/status", {status: byId("status").value, note: byId("note").value});
    byId("note").value = "";
    await refresh();
    displayTicket(ticket);
    notice("Ticket status updated.");
  } catch (error) { showError(error); }
});
async function rate(helpful) {
  if (selected === null) return;
  const ticket = await request("/api/tickets/" + selected + "/feedback", {helpful});
  await refresh();
  displayTicket(ticket);
  notice("Feedback recorded.");
}
byId("helpful").addEventListener("click", () => rate(true).catch(showError));
byId("unhelpful").addEventListener("click", () => rate(false).catch(showError));
Promise.all([refresh(), showKnowledge()]).then(() => queue.length && select(queue[0].id)).catch(showError);
