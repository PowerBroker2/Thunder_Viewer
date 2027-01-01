"""Outbound relay client, shared by the viewer and integration tests."""
import ssl

from websockets.sync.client import connect

from room_protocol import MAX_MESSAGE, RoomCipher


class RoomClient:
    def __init__(self, invite, tls=None):
        self.invite = invite
        self.cipher = RoomCipher(invite)
        self.tls = tls if tls is not None else ssl.create_default_context()

    def connect(self):
        return connect(self.invite.endpoint, ssl=self.tls,
                       additional_headers={"Authorization": f"Bearer {self.invite.token}"},
                       compression=None, max_size=MAX_MESSAGE, max_queue=16,
                       open_timeout=3, close_timeout=1)
