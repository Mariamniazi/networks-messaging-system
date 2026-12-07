// Network side of the phone app (Member 4).
// Handles: connecting, login, auto-reconnect, sync after offline, outbox.

class ChatConnection {
  constructor(proto, handlers) {
    this.codec = CODECS[proto] || CODECS.json;
    this.h = handlers;         // callbacks into the UI (app.js)
    this.ws = null;
    this.auth = null;          // {type:"LOGIN"/"REGISTER", username, password} or {type:"RESUME", token}
    this.user = null;
    this.lastSeq = 0;          // highest seq we have -> sent in SYNC
    this.seen = new Set();     // seq numbers already shown -> no duplicates
    this.outbox = new Map();   // id -> SEND message not yet ACKed -> no loss
    this.ready = false;        // logged in AND synced
    this.lastHeard = 0;
    this.retryTimer = null;

    // Detect a dead connection (e.g. airplane mode) even if the browser
    // never fires "close": the server PINGs every 3 s, so 8 s of silence = dead.
    setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN &&
          Date.now() - this.lastHeard > 8000) {
        this.h.status("reconnecting");
        this.ws.close();
        this.reconnectSoon(0);
      }
    }, 1000);
    // Network came back -> open a fresh socket right away, no user action needed.
    // (The old socket may still look "open" after airplane mode, so we replace it.)
    window.addEventListener("online", () => this.forceReconnect());
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && (!this.ws || this.ws.readyState > 1)) this.reconnectSoon(0);
    });
  }

  start(auth) { this.auth = auth; this.open(); }

  open() {
    clearTimeout(this.retryTimer);
    if (this.ws && this.ws.readyState <= 1) return;     // already connecting/open
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${scheme}://${location.host}/ws?proto=${this.codec.name}`);
    this.ws = ws;
    this.h.status("connecting");
    ws.onopen = () => { this.lastHeard = Date.now(); this.send(this.auth); };
    ws.onmessage = (e) => {
      if (ws !== this.ws) return;                      // old socket, ignore
      this.lastHeard = Date.now();
      let msg;
      try { msg = this.codec.decode(e.data); } catch (err) { console.warn(err); return; }
      this.onMessage(msg);
    };
    ws.onclose = () => {
      if (ws !== this.ws) return;
      this.ready = false;
      this.h.status("offline");
      if (this.auth) this.reconnectSoon(1500);
    };
  }

  forceReconnect() {
    if (!this.auth) return;
    const old = this.ws;
    this.ws = null;            // events from the old socket are now ignored
    this.ready = false;
    if (old) try { old.close(); } catch (e) {}
    this.open();
  }

  reconnectSoon(ms) {
    if (!this.auth) return;
    clearTimeout(this.retryTimer);
    this.retryTimer = setTimeout(() => this.open(), ms);
  }

  send(msg) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(this.codec.encode(msg));
      return true;
    }
    return false;
  }

  // ---- incoming ----
  onMessage(msg) {
    switch (msg.type) {
      case "AUTH_OK":
        this.user = msg.user;
        this.auth = { type: "RESUME", token: msg.token };  // reconnect with token
        localStorage.setItem("token", msg.token);
        this.loadOutbox();
        this.h.loggedIn(msg.user);
        this.send({ type: "SYNC", last_seq: this.lastSeq });
        break;
      case "SYNC_DONE":
        this.ready = true;
        this.h.status("online");
        for (const m of this.outbox.values()) this.send(m);  // re-send unACKed
        break;
      case "MSG":
        if (this.seen.has(msg.seq)) return;                 // duplicate -> drop
        if (msg.from === this.user && this.outbox.has(msg.id)) {
          this.outbox.delete(msg.id); this.saveOutbox();     // our own, acts as ACK
        }
        this.seen.add(msg.seq);
        this.lastSeq = Math.max(this.lastSeq, msg.seq);
        this.h.message(msg);
        break;
      case "ACK": {
        const m = this.outbox.get(msg.id);
        this.outbox.delete(msg.id); this.saveOutbox();
        if (!this.seen.has(msg.seq)) {
          this.seen.add(msg.seq);
          this.lastSeq = Math.max(this.lastSeq, msg.seq);
          this.h.acked(msg.id, msg.seq, msg.ts, m);
        }
        break;
      }
      case "PING": this.send({ type: "PONG", t: msg.t }); break;
      case "USERS": this.h.users(msg.users, msg.online); break;
      case "GROUP": this.h.group(msg); break;
      case "ERROR":
        if (["login_failed", "register_failed", "bad_token"].includes(msg.code)) {
          this.auth = null;
          localStorage.removeItem("token");
          this.ws.close();
        }
        if (msg.id && this.outbox.has(msg.id)) { this.outbox.delete(msg.id); this.saveOutbox(); }
        this.h.error(msg);
        break;
    }
  }

  // ---- outgoing chat ----
  sendChat(target, body) {
    // target = {to:"bob"} or {group: 3}
    const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    const msg = { type: "SEND", id, ...target, body };
    this.outbox.set(id, msg); this.saveOutbox();
    if (this.ready) this.send(msg);          // else sent after next SYNC_DONE
    return msg;
  }

  createGroup(name, members) { this.send({ type: "GROUP_CREATE", name, members }); }

  // Outbox survives a page reload (kept in this phone's storage).
  saveOutbox() {
    try { localStorage.setItem("outbox_" + this.user, JSON.stringify([...this.outbox.values()])); } catch (e) {}
  }
  loadOutbox() {
    try {
      for (const m of JSON.parse(localStorage.getItem("outbox_" + this.user) || "[]"))
        this.outbox.set(m.id, m);
    } catch (e) {}
  }

  logout() {
    this.auth = null;
    localStorage.removeItem("token");
    if (this.ws) this.ws.close();
  }
}
