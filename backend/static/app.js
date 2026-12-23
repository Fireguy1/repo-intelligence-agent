"use strict";

const byId = (id) => document.getElementById(id);
const history = byId("history");
const requestInput = byId("request");
const status = byId("status");
let thread = sessionStorage.getItem("repo-agent-thread") || crypto.randomUUID();
sessionStorage.setItem("repo-agent-thread", thread);
let busy = false;
let pending = null;

function entry(title, text, className = "") {
  const article = document.createElement("article");
  article.className = className;
  const heading = document.createElement("h2");
  heading.textContent = title;
  const body = document.createElement("pre");
  body.textContent = text;
  article.append(heading, body);
  history.append(article);
  history.scrollTop = history.scrollHeight;
  return article;
}

function showResult(result) {
  if (result.rows) {
    const lines = [result.columns, ...result.rows].map(row => row.join(" | "));
    if (result.truncated) lines.push("First 50 rows shown.");
    entry("Sample issue report", result.sql + "\n\n" + lines.join("\n"));
  } else if (result.matches) {
    entry("Code search", result.matches.map((item) =>
      `${item.path}:${item.line}  ${item.name}\n${item.excerpt || ""}`).join("\n") || "No matching code symbols.");
  } else if (result.counts) {
    entry("Sample issues", Object.entries(result.counts).map(([key, count]) =>
      `${key}: ${count}`).join("\n"));
  } else if (result.draft) {
    const note = result.message || result.url || result.status;
    entry("Issue draft", `${result.draft.title}\n${result.draft.body}\n\n${note}`);
  } else if (result.message) {
    entry("Assistant", result.message);
  }
}

async function call(path, payload) {
  const headers = {"Content-Type": "application/json"};
  if (sessionToken) headers.Authorization = "Bearer " + sessionToken;
  const response = await fetch(path, {
    method: "POST", headers, body: JSON.stringify({thread_id: thread, ...payload}),
  });
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401) byId("connection").open = true;
    throw new Error(typeof data.detail === "string" ? data.detail : "Check the request and try again.");
  }
  return data;
}

function updateButtons() {
  byId("send").disabled = busy || Boolean(pending);
  byId("reset").disabled = busy;
  for (const button of history.querySelectorAll(".approval button")) {
    button.disabled = busy;
  }
}

function showReply(data, alreadyShown = 0) {
  if (data.tools.length) entry(data.summary || "Tools", data.tools.join(" → "));
  data.results.slice(alreadyShown).forEach(showResult);
  pending = data.pending;
  if (pending) {
    const preview = entry("Review issue", `${pending.title}\n${pending.body}\n${pending.repository}`);
    const actions = document.createElement("div");
    actions.className = "approval";
    for (const [label, approved] of [["Approve", true], ["Cancel", false]]) {
      const button = document.createElement("button");
      button.textContent = label;
      button.type = "button";
      button.addEventListener("click", () => submit("/api/approval",
        {action_id: data.pending.id, approved}, actions, data.results.length));
      actions.append(button);
    }
    preview.append(actions);
  }
}

async function submit(path, payload, previousActions, alreadyShown = 0) {
  if (busy) return;
  busy = true;
  status.textContent = "Working…";
  updateButtons();
  try {
    const data = await call(path, payload);
    if (previousActions) previousActions.remove();
    if (payload.request) {
      entry("You", payload.request, "request");
      requestInput.value = "";
    }
    showReply(data, alreadyShown);
    status.textContent = pending ? "Review the issue draft before continuing." : "";
  } catch (error) {
    status.textContent = error.message;
  } finally {
    busy = false;
    updateButtons();
  }
}

byId("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  const request = requestInput.value.trim();
  if (request && !pending) submit("/api/message", {request});
});
byId("reset").addEventListener("click", () => {
  thread = crypto.randomUUID();
  sessionStorage.setItem("repo-agent-thread", thread);
  pending = null;
  history.replaceChildren();
  status.textContent = "";
  updateButtons();
  requestInput.focus();
});
document.querySelectorAll("[data-request]").forEach((button) => {
  button.addEventListener("click", () => {
    requestInput.value = button.dataset.request;
    requestInput.focus();
  });
});

async function loadThread() {
  if (busy) return;
  const loadedThread = thread;
  const headers = {};
  if (sessionToken) headers.Authorization = "Bearer " + sessionToken;
  try {
    const response = await fetch(`/api/thread/${loadedThread}`, {headers});
    if (response.status === 401) {
      byId("connection").open = true;
      return;
    }
    if (!response.ok) return;
    const data = await response.json();
    if (loadedThread === thread && data.pending && !pending && !busy) {
      showReply(data);
      updateButtons();
      status.textContent = "Review the pending issue draft before continuing.";
    }
  } catch {
    status.textContent = "The local server could not be reached.";
  }
}

let sessionToken = "";
byId("token").addEventListener("change", async (event) => {
  const secret = event.target.value.trim();
  event.target.value = "";
  sessionToken = "";
  if (!secret) return;
  try {
    const response = await fetch("/api/token", {method: "POST",
      headers: {Authorization: "Bearer " + secret}});
    if (!response.ok) throw new Error();
    sessionToken = (await response.json()).access_token;
    status.textContent = "Signed in for 30 minutes.";
    await loadThread();
  } catch {
    status.textContent = "Sign-in failed. Check your operator secret.";
  }
});
loadThread();
