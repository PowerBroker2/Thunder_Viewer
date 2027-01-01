import os
import socket
import sys
import unittest
from time import monotonic
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QProcess
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from stream_thread import HOST_HANDSHAKE, PROTOCOL
from Thunder_Viewer import AppWindow


class TacviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, condition):
        deadline = monotonic() + 4
        while not condition():
            self.assertLess(monotonic(), deadline, self.window.ui.tacview_state.text())
            QTest.qWait(10)

    def setUp(self):
        self.window = AppWindow()
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            self.port = server.getsockname()[1]
        self.window.ui.live_telem_port.setValue(self.port)

    def tearDown(self):
        self.window.close()
        self.wait_for(lambda: self.window.stream_th is None)

    def test_open_waits_for_listener_and_handles_boolean(self):
        self.window.ui.tacview_path.setText(sys.executable)
        with patch.object(QProcess, "startDetached", return_value=True) as launch:
            self.window.launch_live()
            self.wait_for(lambda: launch.called)
            launch.assert_called_once_with(sys.executable, ["/ConnectRealTimeTelemetry"])
            self.assertIn(f"127.0.0.1:{self.port}", self.window.statusBar().currentMessage())
            self.assertIsNone(self.window.rec_th)

    def test_fragmented_handshake_and_idle_reconnect(self):
        self.window.ui.live_telem.setChecked(True)
        self.wait_for(lambda: self.window.tacview_listening)
        for _ in range(2):
            with socket.create_connection(("127.0.0.1", self.port), timeout=2) as connection:
                with connection.makefile("rb") as stream:
                    self.assertEqual(stream.read(len(HOST_HANDSHAKE)), HOST_HANDSHAKE)
                    connection.sendall(PROTOCOL[:9])
                    QTest.qWait(30)
                    self.assertFalse(self.window.ui.tacview_state.text().startswith("Tacview connected"))
                    connection.sendall(PROTOCOL[9:] + b"Test client\n0\0")
                    self.assertEqual(stream.readline(), b"FileType=text/acmi/tacview\n")
                    self.assertEqual(stream.readline(), b"FileVersion=2.2\n")
                    self.assertTrue(stream.readline().startswith(b"0,ReferenceTime="))
                    self.wait_for(lambda: self.window.ui.tacview_state.text().startswith("Tacview connected"))
                    self.window.send_to_stream("#0\n1,T=0|0|120,Name=Example,Type=Air+FixedWing\n")
                    self.assertTrue(stream.readline().startswith(b"#"))
                    self.assertIn(b"Name=Example", stream.readline())
            self.wait_for(lambda: self.window.ui.tacview_state.text().startswith("Waiting for Tacview"))
