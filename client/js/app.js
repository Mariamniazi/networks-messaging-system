// User interface (Member 4): chat list, one separate log per chat, composer.
// Chat keys: "u:<username>" for one-to-one, "g:<groupId>" for groups.
// A group message is only ever put in its g: chat, never in a u: chat.

const $ = (id) => document.getElementById(id);
const state = {
  me: null, users: [], online: new Set(),
  groups: new Map(),      // id -> {name, members}
  chats: new Map(),       // key -> [message objects], sorted by seq
  unread: new Map(),      // key -> count
  current: null,
};
let conn = null;

// ---------------- login ----------------
$("loginForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const mode = e.submitter?.dataset.mode || "LOGIN";
  const proto = document.querySelector("input[name=proto]:checked").value;
  localStorage.setItem("proto", proto);
  $("loginError").textContent = "";
  startConnection(proto, { type: mode, username: $("username").value.trim(),
                           password: $("password").value });
});

function startConnection(proto, auth) {
  if (conn) conn.logout();
  conn = new ChatConnection(proto, {
    status: setStatus, loggedIn, users: onUsers, group: onGroup,
    message: onMessage, acked: onAcked, error: onError,
  });
  $("protoTag").textContent = proto;
  conn.start(auth);
}

// Reopening the page logs back in automatically with the saved token.
const savedToken = localStorage.getItem("token");
if (savedToken) startConnection(localStorage.getItem("proto") || "json",
                                { type: "RESUME", token: savedToken });

$("logoutBtn").onclick = () => { conn.logout(); location.reload(); };

function loggedIn(user) {
  if (state.me && state.me !== user) location.reload();
  state.me = user;
  $("me").textContent = user;
  $("login").classList.add("hidden");
  $("main").classList.remove("hidden");
  // messages still waiting in the outbox (e.g. after a reload) are shown as pending
  for (const m of conn.outbox.values()) addPending(m);
  renderList();
}

function setStatus(s) {
  $("status").textContent = s;
  $("status").className = "status " + s;
}

function onError(msg) {
  if (["login_failed", "register_failed", "bad_token"].includes(msg.code)) {
    $("main").classList.add("hidden");
    $("login").classList.remove("hidden");
    $("loginError").textContent = msg.text;
  } else {
    alertBar(msg.text);
  }
}
function alertBar(text) { $("chatSub").textContent = "⚠ " + text; }

// ---------------- data from server ----------------
function onUsers(users, online) {
  state.users = users.filter(u => u !== state.me);
  state.online = new Set(online);
  renderList();
}

function onGroup(g) {
  state.groups.set(g.group, { name: g.name, members: g.members });
  renderList();
}

function keyOf(m) {
  if (m.group !== undefined && m.group !== null) return "g:" + m.group;
  return "u:" + (m.from === state.me ? m.to : m.from);
}

function insert(key, m) {
  const list = state.chats.get(key) || [];
  list.push(m);
  // sent-but-not-yet-acked messages (no seq) stay at the end
  list.sort((a, b) => (a.seq ?? Infinity) - (b.seq ?? Infinity));
  state.chats.set(key, list);
}

function onMessage(m) {
  const key = keyOf(m);
  // our own message from another device / after sync: replace pending copy
  const list = state.chats.get(key) || [];
  const i = list.findIndex(x => x.pending && x.id === m.id && m.from === state.me);
  if (i >= 0) list.splice(i, 1);
  insert(key, { ...m, pending: false });
  if (key !== state.current) state.unread.set(key, (state.unread.get(key) || 0) + 1);
  renderList();
  if (key === state.current) renderMessages();
}

function addPending(sendMsg) {
  const m = { id: sendMsg.id, from: state.me, to: sendMsg.to, group: sendMsg.group,
              body: sendMsg.body, ts: Date.now(), pending: true };
  const key = keyOf(m);
  if ((state.chats.get(key) || []).some(x => x.id === m.id)) return;
  insert(key, m);
}

function onAcked(id, seq, ts, sendMsg) {
  for (const [key, list] of state.chats) {
    const m = list.find(x => x.id === id && x.from === state.me);
    if (m) {
      Object.assign(m, { seq, ts, pending: false });
      list.sort((a, b) => (a.seq ?? Infinity) - (b.seq ?? Infinity));
      if (key === state.current) renderMessages();
      return;
    }
  }
}

// ---------------- rendering ----------------
function renderList() {
  const ul = $("chatList");
  ul.innerHTML = "";
  const section = (t) => { const li = document.createElement("li"); li.className = "section"; li.textContent = t; ul.append(li); };
  const item = (key, label, online) => {
    const li = document.createElement("li");
    if (key === state.current) li.classList.add("active");
    const left = document.createElement("span");
    if (online !== undefined) {
      const dot = document.createElement("span");
      dot.className = "dot" + (online ? " on" : "");
      left.append(dot);
    }
    left.append(label);
    li.append(left);
    const n = state.unread.get(key);
    if (n) { const b = document.createElement("span"); b.className = "badge"; b.textContent = n; li.append(b); }
    li.onclick = () => openChat(key);
    ul.append(li);
  };
  if (state.groups.size) section("Groups");
  for (const [id, g] of state.groups) item("g:" + id, "# " + g.name);
  section("People");
  for (const u of state.users) item("u:" + u, u, state.online.has(u));
}

function openChat(key) {
  state.current = key;
  state.unread.delete(key);
  $("main").classList.add("in-chat");
  $("text").disabled = $("sendBtn").disabled = false;
  if (key.startsWith("g:")) {
    const g = state.groups.get(Number(key.slice(2)));
    $("chatTitle").textContent = "# " + g.name;
    $("chatSub").textContent = g.members.join(", ");
  } else {
    const u = key.slice(2);
    $("chatTitle").textContent = u;
    $("chatSub").textContent = state.online.has(u) ? "online" : "offline";
  }
  renderList();
  renderMessages();
  $("text").focus();
}

$("backBtn").onclick = () => { state.current = null; $("main").classList.remove("in-chat"); renderList(); };

function renderMessages() {
  const ol = $("messages");
  ol.innerHTML = "";
  const isGroup = state.current.startsWith("g:");
  for (const m of state.chats.get(state.current) || []) {
    const li = document.createElement("li");
    if (m.from === state.me) li.classList.add("mine");
    if (m.pending) li.classList.add("pending");
    if (isGroup && m.from !== state.me) {
      const f = document.createElement("div"); f.className = "from"; f.textContent = m.from; li.append(f);
    }
    const body = document.createElement("div");
    body.className = "body";
    body.textContent = m.body;               // textContent: shown exactly as typed, never as HTML
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = new Date(m.ts).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
                       + (m.pending ? " ⏱" : " ✓");
    li.append(body, meta);
    ol.append(li);
  }
  ol.scrollTop = ol.scrollHeight;
}

// ---------------- sending ----------------
$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const body = $("text").value;
  if (!body.trim() || !state.current) return;
  const target = state.current.startsWith("g:")
    ? { group: Number(state.current.slice(2)) } : { to: state.current.slice(2) };
  addPending(conn.sendChat(target, body));
  $("text").value = "";
  autoGrow();
  renderMessages();
});
// Enter sends on a laptop; Shift+Enter = new line. On phones use the Send button.
$("text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !("ontouchstart" in window)) {
    e.preventDefault(); $("composer").requestSubmit();
  }
});
const autoGrow = () => { const t = $("text"); t.style.height = "auto"; t.style.height = t.scrollHeight + "px"; };
$("text").addEventListener("input", autoGrow);

// ---------------- groups ----------------
$("newGroupBtn").onclick = () => {
  const box = $("groupMembers");
  box.innerHTML = "";
  for (const u of state.users) {
    const l = document.createElement("label");
    const c = document.createElement("input");
    c.type = "checkbox"; c.value = u;
    l.append(c, u);
    box.append(l);
  }
  $("groupName").value = "";
  $("groupDialog").showModal();
};
$("groupDialog").addEventListener("close", () => {
  if ($("groupDialog").returnValue !== "create") return;
  const members = [...$("groupMembers").querySelectorAll("input:checked")].map(c => c.value);
  const name = $("groupName").value.trim();
  if (name && members.length >= 2) conn.createGroup(name, members);
  else alertBar("A group needs a name and at least 2 other members");
});
