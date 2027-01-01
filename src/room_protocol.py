"""Private room invites and the versioned telemetry format."""
import json
import re
import secrets
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

from cryptography.fernet import Fernet, InvalidToken

MAX_MESSAGE = 2048
FRAME_TTL = 15
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")
PEER_RE = re.compile(r"[0-9a-f]{32}")
FIELDS = {"v", "peer", "seq", "name", "aircraft", "position"}


@dataclass(frozen=True)
class Invite:
    endpoint: str
    token: str = field(repr=False)
    key: bytes = field(repr=False)

    @classmethod
    def parse(cls, value):
        url = urlsplit(value)
        # Reading port also rejects invalid or out-of-range port values.
        port = url.port
        if (url.scheme != "wss" or not url.hostname or port == 0 or
                url.username is not None or url.password is not None or url.query):
            raise ValueError("Use a wss:// room invite.")
        token, separator, key = url.fragment.partition(".")
        if not separator or not TOKEN_RE.fullmatch(token):
            raise ValueError("Invalid room invite.")
        try:
            key = key.encode("ascii")
            Fernet(key)
        except (ValueError, UnicodeError) as exc:
            raise ValueError("Invalid room encryption key.") from exc
        return cls(urlunsplit(url._replace(fragment="")), token, key)

    @classmethod
    def new(cls, endpoint):
        return cls.parse(f"{endpoint}#{secrets.token_urlsafe(32)}.{Fernet.generate_key().decode('ascii')}")

    def link(self):
        return f"{self.endpoint}#{self.token}.{self.key.decode('ascii')}"


def validate_frame(frame):
    if not isinstance(frame, dict) or set(frame) != FIELDS:
        raise ValueError("Unexpected telemetry fields.")
    peer, seq = frame["peer"], frame["seq"]
    if (type(frame["v"]) is not int or frame["v"] != 1 or
            not isinstance(peer, str) or not PEER_RE.fullmatch(peer) or
            type(seq) is not int or not 0 <= seq < 2**63):
        raise ValueError("Invalid telemetry identity.")
    for key in ("name", "aircraft"):
        value = frame[key]
        if not isinstance(value, str) or not 1 <= len(value) <= 64 or not value.isprintable():
            raise ValueError("Invalid telemetry label.")
    position = frame["position"]
    if not isinstance(position, list) or len(position) != 6:
        raise ValueError("Invalid telemetry position.")
    limits = (180, 90, 1_000_000, 360, 360, 360)
    if any(type(value) not in (int, float) or not -limit <= value <= limit
           for value, limit in zip(position, limits)):
        raise ValueError("Invalid telemetry coordinate.")
    return frame


class RoomCipher:
    def __init__(self, invite):
        self.cipher = Fernet(invite.key)
        self.peer = secrets.token_hex(16)
        self.sequence = 0
        self.sequences = {}

    def encode(self, sample):
        frame = validate_frame(dict(sample, v=1, peer=self.peer, seq=self.sequence))
        self.sequence += 1
        return self.cipher.encrypt(json.dumps(frame, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode())

    def decode(self, message):
        if not isinstance(message, bytes) or len(message) > MAX_MESSAGE:
            return None
        try:
            frame = validate_frame(json.loads(self.cipher.decrypt(message, ttl=FRAME_TTL)))
        except (InvalidToken, ValueError, UnicodeError, RecursionError):
            return None
        peer, sequence = frame["peer"], frame["seq"]
        if peer == self.peer or sequence <= self.sequences.get(peer, -1):
            return None
        if peer not in self.sequences and len(self.sequences) >= 256:
            return None
        self.sequences[peer] = sequence
        return frame
