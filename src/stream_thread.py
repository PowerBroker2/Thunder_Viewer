import datetime as dt
from queue import Empty, Full, Queue
from select import select
from socketserver import TCPServer, BaseRequestHandler
from threading import Event
from time import monotonic

from PySide6.QtCore import QThread, Signal

from constants import ACMI_HEADER_TEXT


TACVIEW_HOST = "127.0.0.1"
TACVIEW_PORT = 42674
PROTOCOL = b"XtraLib.Stream.0\nTacview.RealTimeTelemetry.0\n"
HOST_HANDSHAKE = PROTOCOL + b"Thunder Viewer\n\0"


class StreamThread(QThread):
    connection_changed = Signal(bool)
    listening = Signal()
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.port = parent.ui.live_telem_port.value()
        self.stop_event = Event()
        self.frames = Queue(maxsize=100)
        self.client_active = Event()
        self.started_at = monotonic()
        self.reference_time = dt.datetime.utcnow()

    def enqueue(self, line):
        if not self.client_active.is_set():
            return
        _, separator, properties = line.partition("\n")
        if not separator:
            return
        line = f"#{monotonic() - self.started_at:.3f}\n{properties}"
        try:
            self.frames.put_nowait(line)
        except Full:
            try:
                self.frames.get_nowait()
            except Empty:
                pass
            self.frames.put_nowait(line)

    def stop(self):
        self.stop_event.set()

    def run(self):
        try:
            with StreamServer((TACVIEW_HOST, self.port), StreamHandler) as server:
                server.timeout = 0.2
                server.stop_event = self.stop_event
                server.frames = self.frames
                server.client_active = self.client_active
                server.reference_time = self.reference_time
                server.connection_changed = self.connection_changed
                self.listening.emit()
                while not self.stop_event.is_set():
                    server.handle_request()
        except OSError as exc:
            self.failed.emit(f"Tacview server could not start: {exc}")


class StreamServer(TCPServer):
    allow_reuse_address = True


class StreamHandler(BaseRequestHandler):
    def receive_handshake(self):
        handshake = bytearray()
        deadline = monotonic() + 3
        while len(handshake) < 1024 and not self.server.stop_event.is_set():
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            self.request.settimeout(min(0.2, remaining))
            try:
                chunk = self.request.recv(1024 - len(handshake))
            except TimeoutError:
                continue
            if not chunk:
                break
            handshake.extend(chunk)
            if b"\0" in handshake:
                fields = handshake.split(b"\0", 1)[0].split(b"\n")
                return len(fields) == 4 and handshake.startswith(PROTOCOL)
        return False

    def handle(self):
        connected = False
        self.request.settimeout(0.5)
        try:
            self.request.sendall(HOST_HANDSHAKE)
            if not self.receive_handshake():
                return
            self.request.settimeout(0.5)
            header = ACMI_HEADER_TEXT.format(reftime=self.server.reference_time.isoformat())
            self.request.sendall(header.encode("utf-8"))
            while True:
                try:
                    self.server.frames.get_nowait()
                except Empty:
                    break
            connected = True
            self.server.client_active.set()
            self.server.connection_changed.emit(True)
            while not self.server.stop_event.is_set():
                # After the handshake Tacview sends no application data. A readable
                # socket signals closure or unexpected input, even between samples.
                if select([self.request], [], [], 0)[0]:
                    return
                try:
                    frame = self.server.frames.get(timeout=0.2)
                except Empty:
                    continue
                self.request.sendall(frame.encode("utf-8"))
        except OSError:
            return
        finally:
            if connected:
                self.server.client_active.clear()
                self.server.connection_changed.emit(False)
