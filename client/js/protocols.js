// Browser side of the two application-layer protocols (Member 2).
// Must match protocols/json_protocol.py and protocols/tlmp_protocol.py exactly.

const INT_FIELDS = new Set(["seq", "last_seq", "ts", "t", "group", "count"]);
const LIST_FIELDS = new Set(["users", "online", "members"]);
const utf8 = new TextEncoder();

// ---------- Protocol A: JSON ----------
const JsonCodec = {
  name: "json",
  encode: (msg) => JSON.stringify(msg),     // escapes quotes, \ and new lines
  decode: (text) => JSON.parse(text),
};

// ---------- Protocol B: TLMP (our HTTP-like text protocol) ----------
//   TLMP/1 SEND\nId: x1\nTo: bob\nLength: 2\n\nhi
const headerName = (f) => f.split("_").map(p => p[0].toUpperCase() + p.slice(1)).join("-");
const fieldName = (h) => h.trim().toLowerCase().replace(/-/g, "_");
const enc = (v) => encodeURIComponent(String(v));

const TlmpCodec = {
  name: "tlmp",
  encode(msg) {
    const lines = [`TLMP/1 ${msg.type}`];
    for (const [k, v] of Object.entries(msg)) {
      if (k === "type" || k === "body" || v === undefined || v === null) continue;
      lines.push(`${headerName(k)}: ${LIST_FIELDS.has(k) ? v.map(enc).join(",") : enc(v)}`);
    }
    if (msg.body !== undefined) lines.push(`Length: ${utf8.encode(msg.body).length}`);
    return lines.join("\n") + "\n\n" + (msg.body ?? "");
  },
  decode(text) {
    const cut = text.indexOf("\n\n");
    if (cut < 0) throw new Error("TLMP: missing empty line");
    const lines = text.slice(0, cut).split("\n");
    const body = text.slice(cut + 2);
    const [version, type] = lines[0].split(" ");
    if (version !== "TLMP/1") throw new Error("TLMP: bad start line");
    const msg = { type };
    let length = null;
    for (const line of lines.slice(1)) {
      const i = line.indexOf(":");
      const f = fieldName(line.slice(0, i));
      const v = line.slice(i + 1).trim();
      if (f === "length") length = parseInt(v, 10);
      else if (LIST_FIELDS.has(f)) msg[f] = v ? v.split(",").map(decodeURIComponent) : [];
      else if (INT_FIELDS.has(f)) msg[f] = parseInt(decodeURIComponent(v), 10);
      else msg[f] = decodeURIComponent(v);
    }
    if (length !== null) {
      if (utf8.encode(body).length !== length) throw new Error("TLMP: Length mismatch");
      msg.body = body;
    }
    return msg;
  },
};

const CODECS = { json: JsonCodec, tlmp: TlmpCodec };
