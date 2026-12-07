"""Protocol A: JSON messages (Member 2).

One WebSocket text frame = one JSON object.
Example:  {"type":"SEND","id":"k3j9","to":"bob","body":"hi \"there\""}

Encapsulation: JSON escapes quotes, backslashes and new lines inside strings,
so the body arrives exactly as typed. WebSocket framing keeps every message
separate (never merged or split).
"""
import json

from .base import Codec, ProtocolError, INT_FIELDS


class JsonCodec(Codec):
    name = "json"

    def encode(self, msg: dict) -> str:
        # ensure_ascii=False keeps Arabic readable and smaller on the wire
        return json.dumps(msg, ensure_ascii=False, separators=(",", ":"))

    def decode(self, text: str) -> dict:
        try:
            msg = json.loads(text)
        except (json.JSONDecodeError, TypeError) as e:
            raise ProtocolError(f"bad JSON: {e}") from e
        self.check(msg)
        for f in INT_FIELDS & msg.keys():
            if not isinstance(msg[f], int):
                raise ProtocolError(f"field {f} must be an integer")
        return msg
