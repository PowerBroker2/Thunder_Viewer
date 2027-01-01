import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from time import monotonic
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from Thunder_Viewer import AppWindow
from relay import Relay
from room_protocol import Invite
from test_relay import local_tls


class RoomDashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, condition):
        deadline = monotonic() + 6
        while not condition():
            self.assertLess(monotonic(), deadline, "Room dashboard operation timed out")
            QTest.qWait(20)

    def test_host_copy_join_and_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            server_tls, client_tls = local_tls(root)

            async def local_disposable(executable, ready):
                room = Invite.new("wss://localhost")
                async with Relay([room.token]).listen("127.0.0.1", 0, server_tls) as server:
                    port = server.sockets[0].getsockname()[1]
                    ready(Invite(f"wss://127.0.0.1:{port}", room.token, room.key))
                    await asyncio.Future()

            with (
                patch("relay_thread.run_disposable", side_effect=local_disposable),
                patch("room_client.ssl.create_default_context", return_value=client_tls),
                patch.object(AppWindow, "tunnel_executable", return_value="test-cloudflared"),
            ):
                host, guest = AppWindow(), AppWindow()
                host.ui.acmi_path.setText(str(root / "host"))
                guest.ui.acmi_path.setText(str(root / "guest"))
                try:
                    host.ui.host_relay.click()
                    self.wait_for(lambda: host.ui.copy_invite.isEnabled())
                    host.ui.copy_invite.click()
                    guest.ui.room_invite.setText(self.app.clipboard().text())
                    guest.ui.join_room.click()
                    connected = "Private telemetry room connected."
                    self.wait_for(lambda: all(window.ui.room_state.text() == connected
                                              for window in (host, guest)))
                    self.assertEqual(guest.ui.room_invite.text(), "")
                    self.assertTrue(all(window.rec_th is None for window in (host, guest)))

                    host.remote_th.submit({"name": "Host fixture", "aircraft": "Fixture",
                                           "position": [1, 2, 100, 0, 0, 0]})
                    self.wait_for(lambda: bool(guest.player_names) and any((root / "guest" / "remote").glob("*.acmi")))
                    self.assertIn("Host fixture", guest.player_names[0])
                    self.assertEqual(guest.ui.manage_players.text(), "Players (1)…")

                    host.ui.stop_relay.click()
                    self.wait_for(lambda: host.relay_th is None and host.remote_th is None)
                    self.assertFalse(host.ui.copy_invite.isEnabled())
                    guest.ui.leave_room.click()
                    self.wait_for(lambda: guest.remote_th is None)
                    self.assertEqual(guest.ui.room_state.text(), "Not in a room")
                finally:
                    host.close()
                    guest.close()
                    self.wait_for(lambda: all(window.relay_th is None and window.remote_th is None
                                              for window in (host, guest)))
                    self.app.clipboard().clear()
