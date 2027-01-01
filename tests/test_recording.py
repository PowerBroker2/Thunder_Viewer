import os
import struct
import tempfile
import unittest
from pathlib import Path
from time import monotonic
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from WarThunder import mapinfo, telemetry
from pySerialTransfer import pySerialTransfer as transfer

from Thunder_Viewer import AppWindow


class RecordingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, predicate):
        deadline = monotonic() + 5
        while not predicate():
            self.assertLess(monotonic(), deadline, self.window.statusBar().currentMessage())
            QTest.qWait(10)

    def test_record_stop_restart_and_usb(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            response_data = {
                mapinfo.URL_MAP_INFO: {
                    "map_generation": "Fixture",
                    "map_min": [0, 0],
                    "map_max": [1000, 1000],
                    "grid_size": [1, 1],
                    "grid_zero": [0, 0],
                },
                mapinfo.URL_MAP_OBJ: [{"icon": "Player", "x": 0.25, "y": 0.25}],
                telemetry.URL_INDICATORS: {"valid": True, "type": "Fixture aircraft", "compass1": 45},
                telemetry.URL_STATE: {"valid": True, "H, m": 120, "IAS, km/h": 180, "Mfuel0, kg": 0},
            }

            def response(url, **kwargs):
                return Mock(json=lambda: response_data[url])

            wire = Mock(is_open=True)
            serial_packets = []

            def write_to_wire(data):
                serial_packets.append(bytes(data))
                return len(data)

            wire.write.side_effect = write_to_wire

            with (
                patch.object(telemetry.requests, "get", side_effect=response),
                patch.object(transfer, "serial_ports", return_value=["COM99"]),
                patch.object(transfer.serial, "Serial", return_value=wire),
            ):
                self.window = AppWindow()
                try:
                    self.window.ui.acmi_path.setText(str(root / "logs"))
                    self.window.ui.live_telem.setChecked(False)
                    self.window.ui.live_usb.setChecked(True)
                    self.window.ui.usb_baud.setCurrentText("115200")
                    for expected_files in (1, 2):
                        packets_before_start = len(serial_packets)
                        self.window.record_data()
                        self.wait_for(lambda: len(serial_packets) > packets_before_start)
                        if expected_files == 1:
                            self.window.stop_recording_data()
                        else:
                            self.window.close()
                        self.wait_for(lambda: self.window.rec_th is None)
                        if expected_files == 1:
                            self.assertTrue(self.window.ui.record.isEnabled())
                        self.assertEqual(self.window.ui.record_state.text(), "Stopped")
                        paths = sorted((root / "logs").glob("*.acmi"))
                        self.assertEqual(len(paths), expected_files)
                        log = paths[-1].read_text(encoding="utf-8-sig")
                        self.assertTrue(log.startswith("FileType=text/acmi/tacview\nFileVersion=2.2\n"))
                        self.assertIn("Name=Fixture aircraft", log)
                        self.assertIn("FuelVolume=0", log)
                        self.assertIn("synthetic origin", log)
                        position = log.split("T=", 1)[1].split(",", 1)[0]
                        lon, lat, altitude, _, _, heading = map(float, position.split("|"))
                        self.assertAlmostEqual(lon, 0.0022458, places=6)
                        self.assertAlmostEqual(lat, 0.0067374, places=6)
                        self.assertEqual((altitude, heading), (120, 45))

                    packet = serial_packets[-1]
                    self.assertEqual(packet[0], transfer.START_BYTE)
                    self.assertEqual(packet[2], struct.calcsize("<ffHHHffBB"))
                    _, _, heading, altitude, ias, lat, lon, _, _ = struct.unpack("<ffHHHffBB", packet[3:-1])
                    self.assertEqual((heading, altitude, ias), (45, 120, 180))
                    self.assertAlmostEqual(lat, 0.0067374, places=6)
                    self.assertAlmostEqual(lon, 0.0022458, places=6)
                    self.assertEqual(wire.close.call_count, 2)
                finally:
                    self.window.close()
                    self.wait_for(lambda: self.window.rec_th is None)

    def test_failed_start_and_waiting_for_match(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            invalid_folder = root / "existing-file"
            invalid_folder.touch()
            with patch.object(transfer, "serial_ports", return_value=[]):
                self.window = AppWindow()
            try:
                self.window.ui.live_telem.setChecked(False)
                self.window.ui.live_usb.setChecked(False)
                self.window.ui.acmi_path.setText(str(invalid_folder))
                with self.assertLogs(level="ERROR"):
                    self.window.record_data()
                    self.wait_for(lambda: self.window.rec_th is None)
                self.assertIn("Recording failed", self.window.statusBar().currentMessage())
                self.assertTrue(self.window.ui.record.isEnabled())

                output = root / "logs"
                self.window.ui.acmi_path.setText(str(output))
                with patch.object(
                    telemetry.requests, "get", side_effect=telemetry.ConnectionError("game offline"),
                ) as game_request:
                    self.window.record_data()
                    self.wait_for(lambda: game_request.called)
                    self.window.stop_recording_data()
                    self.wait_for(lambda: self.window.rec_th is None)
                self.assertEqual(list(output.iterdir()), [])
            finally:
                self.window.close()
                self.wait_for(lambda: self.window.rec_th is None)
