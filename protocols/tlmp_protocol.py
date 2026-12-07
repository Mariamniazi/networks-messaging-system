"""Protocol B: TLMP - Text Line Messaging Protocol (Member 2, our own design).

Looks like HTTP. One WebSocket text frame = one TLMP message:

    TLMP/1 SEND            <- start line: version + message type
    Id: k3j9               <- headers, one per line, "Name: value"
    To: bob
    Length: 11             <- size of the body in UTF-8 BYTES
                           <- empty line ends the headers
    hello world            <- body, copied raw (any characters allowed)

Encapsulation rules
  * Header values are percent-encoded (%0A for new line, %3A for ":" ...),
    so a value can never break the line structure.
  * The body is NOT escaped. The receiver reads exactly `Length` bytes, so
    quotes, braces, |, backslashes and real new lines arrive unchanged.
  * List fields (users, online, members) are comma-separated, each item
    percent-encoded.
  * If Length does not match the body, the message is rejected (no silent
    corruption).
"""
from urllib.parse import quote, unquote

from .base import Codec, ProtocolError, INT_FIELDS, LIST_FIELDS

VERSION = "TLMP/1"
SAFE = ""  # percent-encode everything that is not a letter/digit/_.-~


def _header_name(field: str) -> str:
    # last_seq -> Last-Seq
    return "-".join(p.capitalize() for p in field.split("_"))


def _field_name(header: str) -> str:
    # Last-Seq -> last_seq
    return header.strip().lower().replace("-", "_")


class TlmpCodec(Codec):
    name = "tlmp"

    def encode(self, msg: dict) -> str:
        lines = [f"{VERSION} {msg['type']}"]
        body = msg.get("body")
        for field, value in msg.items():
            if field in ("type", "body") or value is None:
                continue
            if field in LIST_FIELDS:
                value = ",".join(quote(str(v), safe=SAFE) for v in value)
            else:
                value = quote(str(value), safe=SAFE)
            lines.append(f"{_header_name(field)}: {value}")
        if body is not None:
            lines.append(f"Length: {len(body.encode('utf-8'))}")
        head = "\n".join(lines) + "\n\n"
        return head + (body if body is not None else "")

    def decode(self, text: str) -> dict:
        head, sep, body = text.partition("\n\n")
        if not sep:
            raise ProtocolError("missing empty line after headers")
        lines = head.split("\n")
        start = lines[0].split(" ")
        if len(start) != 2 or start[0] != VERSION:
            raise ProtocolError(f"bad start line: {lines[0]!r}")
        msg = {"type": start[1]}
        length = None
        for line in lines[1:]:
            name, colon, value = line.partition(":")
            if not colon:
                raise ProtocolError(f"bad header line: {line!r}")
            field, value = _field_name(name), value.strip()
            if field == "length":
                length = int(value)
            elif field in LIST_FIELDS:
                msg[field] = [unquote(v) for v in value.split(",")] if value else []
            elif field in INT_FIELDS:
                try:
                    msg[field] = int(unquote(value))
                except ValueError:
                    raise ProtocolError(f"{field} must be an integer")
            else:
                msg[field] = unquote(value)
        if length is not None:
            raw = body.encode("utf-8")
            if len(raw) != length:
                raise ProtocolError(f"Length says {length} bytes, got {len(raw)}")
            msg["body"] = body
        elif body:
            raise ProtocolError("body present but no Length header")
        return self.check(msg)
