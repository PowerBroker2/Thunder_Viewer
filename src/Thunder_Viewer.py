import os
import re
import sys
from pathlib import Path
from shutil import which
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtCore import QProcess, QSettings, QUrl, Slot, Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QLabel, QLineEdit, QMainWindow,
    QDialogButtonBox, QHBoxLayout, QPushButton, QTableWidgetItem, QVBoxLayout,
)
from pySerialTransfer import pySerialTransfer as transfer
from gui.remotePlayGui import Ui_PlayerManager
from gui.usbFieldsGui import Ui_usbFieldManager
from gui.dashboard import Dashboard
from gui.overlay import Ui_Overlay
from relay_thread import RelayThread
from remote_thread import RemoteThread
from room_protocol import Invite
from stream_thread import TACVIEW_HOST, StreamThread
from record_thread import RecordThread
from constants import APP_DIR, LOGS_DIR


class AppWindow(QMainWindow):
    '''
    Description:
    ------------
    Main GUI window class
    '''
    
    def __init__(self):
        super().__init__()
        self.ui = Dashboard()
        self.ui.setupUi(self)
        self.settings = QSettings("ThunderViewer", "ThunderViewer")
        self.rec_th = self.stream_th = self.remote_th = self.relay_th = None
        self.host_invite = None
        self.relay_error = ""
        self.tacview_listening = False
        self.tacview_launch_pending = False
        self.player_names = []
        self.closing = False

        self.setup_overlay()
        self.setup_player_manager()
        self.setup_usb_manager()
        self.connect_signals()
        self.update_port_list()
        self.ui.acmi_path.setText(self.settings.value("acmi/folder", LOGS_DIR))
        self.ui.acmi_path.setCursorPosition(0)
        tacview = self.settings.value("tacview/executable", "")
        if tacview and os.path.isfile(tacview):
            self.ui.tacview_path.setText(tacview)
        else:
            self.find_tacview_install()
        self.refresh_controls()
        self.show()

    def setup_overlay(self):
        '''
        Description:
        ------------
        TODO
        '''
        
        self.Overlay = QMainWindow()
        self.Overlay_ui = Ui_Overlay()
        self.Overlay_ui.setupUi(self.Overlay)
        
        self.Overlay.setWindowFlags(Qt.WindowStaysOnTopHint |
                                    Qt.FramelessWindowHint  |
                                    Qt.X11BypassWindowManagerHint)
        self.Overlay.setAttribute(Qt.WA_TranslucentBackground)
        
        self.Overlay_ui.telem_table.setStyleSheet("QTableWidget {background-color: transparent;}"
                                                  "QHeaderView::section {background-color: transparent;}"
                                                  "QHeaderView {background-color: transparent;}"
                                                  "QTableCornerButton::section {background-color: transparent;}")
        self.Overlay_ui.telem_table.setColumnCount(3)
        self.Overlay_ui.telem_table.setRowCount(1)
        self.Overlay_ui.field_select_table.setColumnCount(1)
        self.Overlay_ui.field_select_table.setRowCount(0)
        self.Overlay.move(0, 0)
        
        self.overlay_fields = []
        
    def setup_player_manager(self):
        '''
        Description:
        ------------
        TODO
        '''
        
        self.PlayerManager = QMainWindow()
        self.PlayerManager_ui = Ui_PlayerManager()
        self.PlayerManager_ui.setupUi(self.PlayerManager)
    
    def setup_usb_manager(self):
        '''
        Description:
        ------------
        TODO
        '''
        
        self.UsbManager = QMainWindow()
        self.UsbManager_ui = Ui_usbFieldManager()
        self.UsbManager_ui.setupUi(self.UsbManager)
    
    def connect_signals(self):
        '''
        Description:
        ------------
        Connect button clicks to callback functions
        '''
        
        self.ui.tacview_select.clicked.connect(self.get_tacview_install)
        self.ui.acmi_select.clicked.connect(self.get_acmi_dir)
        self.ui.launch_tacview_live.clicked.connect(self.launch_live)
        self.ui.record.clicked.connect(self.record_data)
        self.ui.stop.clicked.connect(self.stop_recording_data)
        self.ui.host_relay.clicked.connect(self.start_relay)
        self.ui.stop_relay.clicked.connect(self.stop_relay)
        self.ui.copy_invite.clicked.connect(self.copy_invite)
        self.ui.relay_settings.clicked.connect(self.configure_tunnel)
        self.ui.join_room.clicked.connect(self.join_room)
        self.ui.leave_room.clicked.connect(self.leave_room)
        self.ui.room_invite.returnPressed.connect(self.join_room)
        self.ui.live_telem.toggled.connect(self.sync_stream)
        self.ui.manage_players.clicked.connect(self.launch_remote_player_window)
        self.PlayerManager_ui.apply.clicked.connect(self.block_players)
        self.ui.manage_usb_fields.clicked.connect(self.UsbManager.show)
        self.UsbManager_ui.apply.clicked.connect(self.update_usb_fields)
        self.ui.port_refresh.clicked.connect(self.update_port_list)
        self.ui.launch_overlay.clicked.connect(self.Overlay.showFullScreen)
        self.Overlay_ui.close_button.clicked.connect(self.Overlay.close)
        
    def find_tacview_install(self):
        program_folders = [Path(os.environ.get(key, default)) for key, default in (
            ("ProgramFiles", r"C:\Program Files"),
            ("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        )]
        candidates = [folder / "Tacview" for folder in program_folders]
        steam_roots = [folder / "Steam" for folder in program_folders]
        if os.name == "nt":
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                    steam_roots.insert(0, Path(winreg.QueryValueEx(key, "SteamPath")[0]))
            except OSError:
                pass
        for root in steam_roots:
            libraries = [root]
            try:
                manifest = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8")
                libraries.extend(Path(path.replace("\\\\", "\\"))
                                 for path in re.findall(r'"path"\s*"([^"]+)"', manifest))
            except (OSError, UnicodeError):
                pass
            candidates.extend(library / "steamapps" / "common" / "Tacview" for library in libraries)
        for folder in candidates:
            for name in ("Tacview64.exe", "Tacview.exe"):
                candidate = folder / name
                if candidate.is_file():
                    self.ui.tacview_path.setText(str(candidate))
                    self.ui.tacview_path.setCursorPosition(0)
                    return

    def get_tacview_install(self):
        path = QFileDialog.getOpenFileName(self, filter='Tacview (Tacview.exe Tacview64.exe)')[0]
        if path:
            self.ui.tacview_path.setText(path)
            self.settings.setValue("tacview/executable", path)
    
    def get_acmi_dir(self):
        path = QFileDialog.getExistingDirectory(self, 'Select Directory', APP_DIR)
        if path:
            self.ui.acmi_path.setText(path)
            self.settings.setValue("acmi/folder", path)
    
    def launch_live(self):
        path = self.ui.tacview_path.text().strip()
        if not os.path.isfile(path):
            self.statusBar().showMessage("Tacview could not start. Check the executable path.", 8000)
            return
        if self.tacview_listening:
            self.open_tacview()
            return
        self.tacview_launch_pending = True
        self.ui.live_telem.setChecked(True)
        self.sync_stream()

    def open_tacview(self):
        path = self.ui.tacview_path.text().strip()
        started = QProcess.startDetached(path, ["/ConnectRealTimeTelemetry"])
        if not (started[0] if isinstance(started, tuple) else started):
            self.statusBar().showMessage("Tacview could not start. Check the executable path.", 8000)
            return
        port = self.ui.live_telem_port.value()
        self.statusBar().showMessage(
            f"In Tacview Real-Time Telemetry, connect to {TACVIEW_HOST}:{port}. Leave the password blank.",
            12000,
        )

    @staticmethod
    def show_state(label, message, active=False, error=False):
        label.setText(message)
        label.setProperty("active", active)
        label.setProperty("error", error)
        label.style().unpolish(label)
        label.style().polish(label)

    def tunnel_executable(self):
        configured = self.settings.value("relay/cloudflared", "")
        if configured and Path(configured).is_file():
            return configured
        bundled = Path(APP_DIR) / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
        if bundled.is_file():
            return str(bundled)
        return which("cloudflared")

    def configure_tunnel(self):
        if self.relay_th is not None:
            return False
        dialog = QDialog(self)
        dialog.setWindowTitle("Tunnel setup")
        dialog.resize(560, 160)
        layout = QVBoxLayout(dialog)
        instructions = QLabel("Choose the Cloudflare tunnel executable used to host a room.")
        instructions.setWordWrap(True)
        layout.addWidget(instructions)
        path = QLineEdit(self.tunnel_executable() or "")
        path.setAccessibleName("Cloudflared executable")
        path.setPlaceholderText("Path to cloudflared")
        browse = QPushButton("Browse…")
        fields = QHBoxLayout()
        fields.addWidget(path, 1)
        fields.addWidget(browse)
        layout.addLayout(fields)

        def select_executable():
            initial = path.text() or str(Path.home() / "Downloads")
            chosen, _ = QFileDialog.getOpenFileName(dialog, "Select cloudflared", initial,
                                                    "Executables (*.exe);;All files (*)")
            if chosen:
                path.setText(chosen)

        browse.clicked.connect(select_executable)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        download = buttons.addButton("Get cloudflared", QDialogButtonBox.ActionRole)
        download.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(
            "https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/"
        )))
        save = buttons.button(QDialogButtonBox.Save)
        save.setEnabled(Path(path.text()).is_file())
        path.textChanged.connect(lambda value: save.setEnabled(Path(value.strip()).is_file()))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted:
            self.settings.setValue("relay/cloudflared", path.text().strip())
            return True
        return False

    def start_relay(self):
        if self.relay_th is not None or self.remote_th is not None or self.closing:
            return
        executable = self.tunnel_executable()
        if not executable:
            if not self.configure_tunnel():
                return
            executable = self.tunnel_executable()
        if not executable:
            return
        self.relay_error = ""
        self.ui.relay_state.setText("Opening the public tunnel…")
        self.relay_th = RelayThread(self, executable)
        self.relay_th.ready.connect(self.relay_ready)
        self.relay_th.failed.connect(self.relay_failed)
        self.relay_th.finished.connect(self.relay_finished)
        self.refresh_controls()
        self.relay_th.start()

    @Slot(object)
    def relay_ready(self, invite):
        if self.relay_th is None or self.relay_th.stopping.is_set():
            return
        self.host_invite = invite
        self.ui.relay_state.setText("Hosting · " + QUrl(invite.endpoint).host())
        self.connect_room(invite)
        self.refresh_controls()

    @Slot(str)
    def relay_failed(self, message):
        self.relay_error = message
        self.statusBar().showMessage("Hosting failed. " + message, 12000)

    def stop_relay(self):
        if self.relay_th is None:
            return
        self.stop_host_connection()
        self.host_invite = None
        self.ui.relay_state.setText("Closing the tunnel…")
        self.relay_th.stop()
        self.refresh_controls()

    def stop_host_connection(self):
        if self.host_invite is not None and self.remote_th is not None:
            if self.remote_th.client.invite == self.host_invite:
                self.leave_room()

    @Slot()
    def relay_finished(self):
        self.stop_host_connection()
        self.host_invite = None
        self.relay_th.deleteLater()
        self.relay_th = None
        self.ui.relay_state.setText("Hosting failed. See the status bar." if self.relay_error else
                                    "The room stays open while this app is hosting.")
        self.refresh_controls()
        self.finish_closing()

    def copy_invite(self):
        if self.host_invite is not None:
            QApplication.clipboard().setText(self.host_invite.link())
            self.statusBar().showMessage("Private invite copied.", 4000)

    def join_room(self):
        if self.remote_th is not None or self.closing:
            return
        try:
            invite = Invite.parse(self.ui.room_invite.text().strip())
        except ValueError:
            self.show_state(self.ui.room_state, "Paste a valid private room invite.", error=True)
            self.ui.room_invite.setFocus()
            return
        self.connect_room(invite)
        if self.remote_th is not None:
            self.ui.room_invite.clear()

    def connect_room(self, invite):
        if self.remote_th is not None or self.closing:
            return
        if not self.ui.acmi_path.text().strip():
            self.show_state(self.ui.room_state, "Choose an ACMI folder before joining.", error=True)
            return
        self.update_player_names([])
        self.show_state(self.ui.room_state, "Connecting…")
        self.remote_th = RemoteThread(self, invite)
        self.remote_th.status.connect(self.room_status)
        self.remote_th.update_names.connect(self.update_player_names)
        self.remote_th.send_stream_data.connect(self.send_to_stream)
        self.remote_th.finished.connect(self.room_finished)
        if self.rec_th is not None:
            self.rec_th.send_remote_sample.connect(self.remote_th.submit)
        self.refresh_controls()
        self.sync_stream()
        self.remote_th.start()

    @Slot(str)
    def room_status(self, message):
        if self.remote_th is not None and not self.remote_th.stop_event.is_set():
            self.show_state(self.ui.room_state, message, active=message == "Private telemetry room connected.")

    def leave_room(self):
        if self.remote_th is None or self.remote_th.stop_event.is_set():
            return
        if self.rec_th is not None:
            self.rec_th.send_remote_sample.disconnect(self.remote_th.submit)
        self.show_state(self.ui.room_state, "Leaving room…")
        self.remote_th.stop()
        self.refresh_controls()

    @Slot()
    def room_finished(self):
        self.remote_th.deleteLater()
        self.remote_th = None
        self.update_player_names([])
        self.show_state(self.ui.room_state, "Not in a room")
        self.refresh_controls()
        self.sync_stream()
        self.finish_closing()

    def record_data(self):
        if self.rec_th is not None or self.closing:
            return
        if not self.ui.acmi_path.text().strip():
            self.statusBar().showMessage("Choose a recording folder.")
            return
        self.show_state(self.ui.record_state, "Starting…")
        self.statusBar().showMessage("Starting recording…")
        self.rec_th = RecordThread(self)
        self.rec_th.ready.connect(self.recording_ready)
        self.rec_th.failed.connect(self.recording_failed)
        self.rec_th.warning.connect(self.statusBar().showMessage)
        self.rec_th.finished.connect(self.recording_finished)
        self.rec_th.send_stream_data.connect(self.send_to_stream)
        self.rec_th.send_overlay_data.connect(self.update_overlay)
        if self.remote_th is not None and not self.remote_th.stop_event.is_set():
            self.rec_th.send_remote_sample.connect(self.remote_th.submit)
        self.refresh_controls()
        self.sync_stream()
        self.rec_th.start()

    @Slot()
    def recording_ready(self):
        if not self.rec_th.stop_event.is_set():
            self.show_state(self.ui.record_state, "Waiting for match telemetry")
            if self.statusBar().currentMessage() == "Starting recording…":
                self.statusBar().clearMessage()

    @Slot(str)
    def recording_failed(self, message):
        self.show_state(self.ui.record_state, "Recording failed", error=True)
        self.statusBar().showMessage(message)

    def stop_recording_data(self):
        if self.rec_th is not None and not self.rec_th.stop_event.is_set():
            self.show_state(self.ui.record_state, "Stopping…")
            self.rec_th.stop()
            self.refresh_controls()

    @Slot()
    def recording_finished(self):
        self.rec_th.deleteLater()
        self.rec_th = None
        if not self.ui.record_state.property("error"):
            self.show_state(self.ui.record_state, "Stopped")
        self.refresh_controls()
        self.sync_stream()
        self.finish_closing()

    def sync_stream(self):
        should_stream = self.ui.live_telem.isChecked() and not self.closing
        if should_stream and self.stream_th is None:
            self.show_state(self.ui.tacview_state, "Starting listener…")
            self.stream_th = StreamThread(self)
            self.stream_th.listening.connect(self.stream_listening)
            self.stream_th.connection_changed.connect(self.stream_connection_changed)
            self.stream_th.failed.connect(self.stream_failed)
            self.stream_th.finished.connect(self.stream_finished)
            self.stream_th.start()
        elif not should_stream and self.stream_th is not None:
            self.tacview_listening = False
            self.tacview_launch_pending = False
            self.stream_th.stop()
        self.refresh_controls()

    @Slot()
    def stream_listening(self):
        if self.stream_th.stop_event.is_set():
            return
        self.tacview_listening = True
        self.stream_connection_changed(False)
        if self.tacview_launch_pending:
            self.tacview_launch_pending = False
            self.open_tacview()

    @Slot(bool)
    def stream_connection_changed(self, connected):
        if self.tacview_listening:
            endpoint = f"{TACVIEW_HOST}:{self.stream_th.port}"
            state = "Tacview connected" if connected else "Waiting for Tacview"
            self.show_state(self.ui.tacview_state, f"{state} · {endpoint}", active=connected)

    @Slot(str)
    def stream_failed(self, message):
        self.tacview_launch_pending = False
        self.show_state(self.ui.tacview_state, "Listener failed", error=True)
        self.statusBar().showMessage(message)

    @Slot()
    def stream_finished(self):
        restart = self.stream_th.stop_event.is_set()
        self.tacview_listening = False
        self.stream_th.deleteLater()
        self.stream_th = None
        if restart:
            self.show_state(self.ui.tacview_state, "Streaming off")
            self.sync_stream()
        else:
            self.ui.live_telem.setChecked(False)
        self.refresh_controls()
        self.finish_closing()

    def finish_closing(self):
        if self.closing and not any((self.rec_th, self.remote_th, self.stream_th, self.relay_th)):
            self.close()

    def closeEvent(self, event):
        if any((self.rec_th, self.remote_th, self.stream_th, self.relay_th)):
            event.ignore()
            self.closing = True
            self.stop_recording_data()
            self.stop_relay()
            self.leave_room()
            self.sync_stream()
            return
        for window in (self.Overlay, self.PlayerManager, self.UsbManager):
            window.close()
        super().closeEvent(event)

    def update_port_list(self):
        '''
        Description:
        ------------
        Find the names of all currently available serial ports
        '''
        
        ports = transfer.serial_ports()
        self.ui.usb_ports.clear()
        self.ui.usb_ports.addItems(ports)
    
    def launch_remote_player_window(self):
        '''
        Description:
        ------------
        TODO
        '''
        
        self.update_player_names(self.player_names)
        self.PlayerManager.show()
    
    @Slot(list)
    def update_player_names(self, names):
        self.player_names = names
        players = self.PlayerManager_ui.player_list
        blocked = self.remote_th.blocked_players if self.remote_th is not None else ()
        players.clear()
        players.addItems(names)
        for index in range(players.count()):
            item = players.item(index)
            item.setSelected(item.text() not in blocked)
        self.ui.manage_players.setText(f"Players ({len(names)})…" if names else "Players…")
    
    @Slot(str)
    def send_to_stream(self, line):
        if self.stream_th is not None:
            self.stream_th.enqueue(line)
    
    @Slot(dict)
    def update_overlay(self, telem_dict):
        if self.ui.record_state.text() == "Waiting for match telemetry":
            self.show_state(self.ui.record_state, "Recording", active=True)
        # find all valid fields
        found_fields = telem_dict.keys()
        
        # remove any fields that are no longer valid
        for i in range(len(self.overlay_fields)-1, -1, -1):
            if self.overlay_fields[i] not in found_fields:
                for row in range(self.Overlay_ui.field_select_table.rowCount()):
                    field = self.Overlay_ui.field_select_table.item(row, 0).text()
                    
                    scrubbed_field = self.overlay_fields[i].replace('_', ' ').upper().split(',')[0]
                    if field == scrubbed_field:
                        self.Overlay_ui.field_select_table.removeRow(row)
                        break
                
                self.overlay_fields.pop(i)
        
        # add new fields
        for field in found_fields:
            if field not in self.overlay_fields:
                self.overlay_fields.append(field)
                
                #add row
                new_row_num = self.Overlay_ui.field_select_table.rowCount()
                self.Overlay_ui.field_select_table.insertRow(new_row_num)
                
                chkBoxItem = QTableWidgetItem()
                chkBoxItem.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                chkBoxItem.setCheckState(Qt.Unchecked)
                chkBoxItem.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                chkBoxItem.setText(field.replace('_', ' ').upper().split(',')[0])
                
                self.Overlay_ui.field_select_table.setItem(new_row_num, 0, chkBoxItem)
                
        selected_fields_list = []
        for row in range(self.Overlay_ui.field_select_table.rowCount()):
            try:
                if self.Overlay_ui.field_select_table.item(row, 0).checkState():
                    selected_fields_list.append(self.Overlay_ui.field_select_table.item(row, 0).text())
            except AttributeError:
                pass
        
        # reset table
        self.Overlay_ui.telem_table.setRowCount(0)
        
        # fill the table with new telemetry data
        index = 0
        for datum in telem_dict.keys():
            datum_str = datum.replace('_', ' ').upper().split(',')[0]
            
            if datum_str in selected_fields_list:
                self.Overlay_ui.telem_table.insertRow(index)
                self.Overlay_ui.telem_table.setItem(index, 0, QTableWidgetItem(datum_str + '   '))
                self.Overlay_ui.telem_table.setItem(index, 1, QTableWidgetItem(str(telem_dict[datum]).upper()))
                index += 1
        
        # apply font color to each cell
        for row in range(self.Overlay_ui.telem_table.rowCount()):
            for col in range(self.Overlay_ui.telem_table.columnCount()):
                try:
                    self.Overlay_ui.telem_table.item(row, col).setForeground(QColor(255, 255, 255))
                except AttributeError:
                    pass
        
        # resize table to contents
        self.Overlay_ui.telem_table.resizeColumnsToContents()
        self.Overlay_ui.telem_table.resizeRowsToContents()
        self.Overlay_ui.telem_table.resize(10000, 10000)
    
    def block_players(self):
        '''
        Description:
        ------------
        TODO
        '''
        
        blocked = []
        
        if self.remote_th is not None:
            players = self.PlayerManager_ui.player_list
            for index in range(players.count()):
                item = players.item(index)
                if not item.isSelected():
                    blocked.append(item.text())
            self.remote_th.blocked_players = tuple(blocked)
    
    def update_usb_fields(self):
        '''
        Description:
        ------------
        TODO
        '''
        
        self.UsbManager.close()
    
    def refresh_controls(self):
        recording = self.rec_th is not None
        joined = self.remote_th is not None
        hosting = self.relay_th is not None
        self.ui.record.setEnabled(not recording and not self.closing)
        self.ui.stop.setEnabled(recording and not self.rec_th.stop_event.is_set())
        self.ui.host_relay.setEnabled(not hosting and not joined and not self.closing)
        self.ui.stop_relay.setEnabled(hosting and not self.relay_th.stopping.is_set())
        self.ui.copy_invite.setEnabled(self.host_invite is not None and not self.closing)
        self.ui.relay_settings.setEnabled(not hosting and not self.closing)
        self.ui.room_invite.setEnabled(not joined and not self.closing)
        self.ui.join_room.setEnabled(not joined and not self.closing)
        self.ui.leave_room.setEnabled(joined and not self.remote_th.stop_event.is_set())
        self.ui.manage_players.setEnabled(joined)
        for control in (self.ui.acmi_path, self.ui.acmi_select):
            control.setEnabled(not recording and not joined)
        for control in (self.ui.usb_ports, self.ui.live_usb, self.ui.port_refresh,
                        self.ui.usb_baud, self.ui.manage_usb_fields, self.ui.team, self.ui.sample_rate):
            control.setEnabled(not recording)
        self.ui.live_telem_port.setEnabled(self.stream_th is None)


def main():
    '''
    Description:
    ------------
    Main program to run
    '''
    
    app = QApplication(sys.argv)
    w   = AppWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()


