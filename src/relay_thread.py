"""Run an on-demand public relay without blocking the Qt event loop."""
import asyncio
from threading import Event

from PySide6.QtCore import QThread, Signal

from relay import run_disposable


class RelayThread(QThread):
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, parent, executable):
        super().__init__(parent)
        self.executable = executable
        self.stopping = Event()
        self.loop = None
        self.task = None

    def stop(self):
        if self.stopping.is_set():
            return
        self.stopping.set()
        if self.loop is not None and self.task is not None:
            try:
                self.loop.call_soon_threadsafe(self.task.cancel)
            except RuntimeError:
                pass  # The event loop has already shut down.

    async def host(self):
        self.loop = asyncio.get_running_loop()
        self.task = asyncio.current_task()
        if not self.stopping.is_set():
            await run_disposable(self.executable, self.ready.emit)

    def run(self):
        try:
            asyncio.run(self.host())
        except asyncio.CancelledError:
            pass
        except asyncio.TimeoutError:
            self.failed.emit("Cloudflare did not assign an address in time.")
        except (OSError, RuntimeError, ValueError) as exc:
            self.failed.emit(str(exc))
