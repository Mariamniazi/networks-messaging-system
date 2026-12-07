"""Application-layer protocols (Member 2).

Every protocol is a "codec": it turns a Python dict (a logical message such as
{"type": "SEND", "to": "bob", "body": "hi"}) into text that travels inside one
WebSocket frame, and turns that text back into the same dict.

The server never looks at raw text. It asks this module for the right codec
and only works with dicts, so adding a third protocol = adding one file here.
"""
from .base import Codec, ProtocolError
from .json_protocol import JsonCodec
from .tlmp_protocol import TlmpCodec

# Name the client sends in the URL (?proto=json or ?proto=tlmp) -> codec object
CODECS = {
    "json": JsonCodec(),
    "tlmp": TlmpCodec(),
}


def get_codec(name: str) -> Codec:
    """Return the codec for a protocol name. Unknown names fall back to JSON."""
    return CODECS.get((name or "json").lower(), CODECS["json"])


__all__ = ["Codec", "ProtocolError", "get_codec", "CODECS"]
