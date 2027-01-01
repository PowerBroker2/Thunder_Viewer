"""Connect recording to the private telemetry room without blocking it."""
import datetime as dt
from pathlib import Path
from queue import Empty, Queue
from threading import Event
from time import monotonic

from PySide6.QtCore import QThread, Signal
from websockets.exceptions import WebSocketException

from constants import ACMI_HEADER_TEXT, acmi_text
from room_client import RoomClient


class RemoteThread(QThread):
    status = Signal(str)
    update_names = Signal(list)
    send_stream_data = Signal(str)

    def __init__(self, parent, invite):
        super().__init__(parent)
        self.client = RoomClient(invite)
        self.stop_event = Event()
        self.pending = Queue(maxsize=1)
        self.log_dir = Path(parent.ui.acmi_path.text()) / "remote"
        self.peers = {}
        self.blocked_players = ()
        self.started = monotonic()
        self.reference = dt.datetime.utcnow()

    def submit(self, sample):
        try:
            self.pending.get_nowait()
        except Empty:
            pass
        self.pending.put_nowait(sample)

    def stop(self):
        self.stop_event.set()

    def handle_frame(self, frame):
        peer = frame["peer"]
        position = "|".join(f"{value:.8f}" for value in frame["position"])
        if peer not in self.peers:
            peer_name = f'{frame["name"]} ({peer[:8]})'
            path = self.log_dir / f"{self.reference:%Y%m%d_%H%M%S_%f}_{peer}.acmi"
            self.peers[peer] = (peer_name, path, format(len(self.peers) + 2, "X"))
            self.update_names.emit([name for name, _, _ in self.peers.values()])
        name, path, object_id = self.peers[peer]
        aircraft = acmi_text(frame["aircraft"])
        stamp = f"#{monotonic() - self.started:.3f}\n"
        properties = f"T={position},Name={aircraft},Type=Air+FixedWing,Pilot={acmi_text(name)}\n"
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            first = not path.exists()
            with path.open("a", encoding="utf-8-sig") as log:
                if first:
                    log.write(ACMI_HEADER_TEXT.format(reftime=self.reference.isoformat()))
                log.write(f"{stamp}1,{properties}")
        except OSError:
            self.status.emit("Remote telemetry received, but its log could not be written.")
        if name not in self.blocked_players:
            self.send_stream_data.emit(f"{stamp}{object_id},{properties}")

    def run(self):
        delay = 1
        while not self.stop_event.is_set():
            try:
                with self.client.connect() as socket:
                    self.status.emit("Private telemetry room connected.")
                    delay = 1
                    while not self.stop_event.is_set():
                        try:
                            sample = self.pending.get_nowait()
                        except Empty:
                            sample = None
                        if sample is not None:
                            try:
                                message = self.client.cipher.encode(sample)
                            except ValueError:
                                message = None
                            if message is not None:
                                socket.send(message)
                        try:
                            message = socket.recv(timeout=0.05)
                        except TimeoutError:
                            continue
                        frame = self.client.cipher.decode(message)
                        if frame is not None:
                            self.handle_frame(frame)
            except (OSError, ValueError, WebSocketException):
                if not self.stop_event.is_set():
                    self.status.emit("Private room unavailable. Reconnecting; local recording continues.")
                    self.stop_event.wait(delay)
                    delay = min(delay * 2, 15)
