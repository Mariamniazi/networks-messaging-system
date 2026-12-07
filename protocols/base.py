"""The shared rules that BOTH protocols follow (Member 2).

Message types (same set in both protocols, only the wire format differs):

  client -> server : REGISTER, LOGIN, RESUME, SEND, SYNC, GROUP_CREATE, PONG
  server -> client : AUTH_OK, ERROR, ACK, MSG, SYNC_DONE, USERS, GROUP, PING

Field rules (so both codecs can encode every message):
  * values are only strings, integers, or lists of strings (no nesting)
  * integer fields are listed in INT_FIELDS, list fields in LIST_FIELDS
  * "body" is the free-text payload; it may contain ANY characters
"""

MESSAGE_TYPES = {
    "REGISTER", "LOGIN", "RESUME", "SEND", "SYNC", "GROUP_CREATE", "PONG",
    "AUTH_OK", "ERROR", "ACK", "MSG", "SYNC_DONE", "USERS", "GROUP", "PING",
}

INT_FIELDS = {"seq", "last_seq", "ts", "t", "group", "count"}
LIST_FIELDS = {"users", "online", "members"}


class ProtocolError(ValueError):
    """Raised when bytes on the wire do not follow the protocol rules."""


class Codec:
    """Interface every protocol implements."""

    name = "base"

    def encode(self, msg: dict) -> str:  # dict -> wire text
        raise NotImplementedError

    def decode(self, text: str) -> dict:  # wire text -> dict
        raise NotImplementedError

    @staticmethod
    def check(msg: dict) -> dict:
        """Shared validation used by both decoders."""
        if not isinstance(msg, dict):
            raise ProtocolError("message must be an object")
        if msg.get("type") not in MESSAGE_TYPES:
            raise ProtocolError(f"unknown message type: {msg.get('type')!r}")
        return msg
