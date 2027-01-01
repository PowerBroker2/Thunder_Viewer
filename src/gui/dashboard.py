from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)


from stream_thread import TACVIEW_PORT


STYLE = """
QMainWindow#ThunderViewer { background: #edf0f3; color: #182330; }
QWidget#dashboard { background: #edf0f3; color: #182330; font-size: 13px; }
QFrame#masthead { background: #182633; }
QLabel#wordmark { color: #f7f9fa; font-size: 19px; font-weight: 700; }
QFrame#section { background: #ffffff; border: 1px solid #d5dce3; border-radius: 5px; }
QLabel, QCheckBox { color: #182330; }
QLabel#sectionTitle { font-size: 17px; font-weight: 700; }
QLabel#subhead { font-weight: 700; }
QLabel#secondary { color: #4d5e70; }
QLabel#state { color: #275c81; font-weight: 600; }
QLabel#state[active="true"] { color: #21604e; }
QLabel#state[error="true"] { color: #a32f35; }
QFrame#rule { background: #e0e5ea; max-height: 1px; min-height: 1px; }
QPushButton, QLineEdit, QSpinBox, QComboBox {
    min-height: 31px; padding: 0 10px; color: #182330;
    background: #ffffff; border: 1px solid #c4ced8; border-radius: 4px;
}
QPushButton { font-weight: 600; padding: 0 12px; }
QPushButton:hover { background: #edf3f8; border-color: #8098ad; }
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 2px solid #316b96;
}
QPushButton[primary="true"] { color: white; background: #245c84; border-color: #245c84; }
QPushButton[primary="true"]:hover { background: #1a4b6e; }
QPushButton[primary="true"]:focus { border: 2px solid #83bde4; }
QPushButton#mastheadAction { background: #253745; color: #f7f9fa; border-color: #526577; }
QPushButton#mastheadAction:hover { background: #334b5f; }
QPushButton:disabled, QPushButton[primary="true"]:disabled, QLineEdit:disabled,
QSpinBox:disabled, QComboBox:disabled { color: #697788; background: #edf0f3; border-color: #d8dfe6; }
QCheckBox { spacing: 7px; }
QStatusBar { background: #e4e9ee; color: #344759; }
"""


def label(text, role=""):
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setTextFormat(Qt.PlainText)
    widget.setWordWrap(True)
    return widget


def button(text, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setProperty("primary", True)
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


def section(title):
    frame = QFrame()
    frame.setObjectName("section")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    layout.addWidget(label(title, "sectionTitle"))
    return frame, layout


def rule():
    frame = QFrame()
    frame.setObjectName("rule")
    frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return frame


class Dashboard:
    def setupUi(self, window):
        window.setObjectName("ThunderViewer")
        window.setWindowTitle("Thunder Viewer")
        window.resize(1000, 640)
        window.setMinimumSize(840, 590)
        QApplication.styleHints().setColorScheme(Qt.ColorScheme.Light)
        QApplication.setStyle("Fusion")
        window.setFont(QFont("Segoe UI", 10))
        window.setStyleSheet(STYLE)
        central = QWidget()
        central.setObjectName("dashboard")
        window.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        masthead = QFrame()
        masthead.setObjectName("masthead")
        bar = QHBoxLayout(masthead)
        bar.setContentsMargins(24, 12, 24, 12)
        bar.addWidget(label("Thunder Viewer", "wordmark"))
        bar.addStretch()
        self.launch_overlay = button("Open overlay")
        self.launch_overlay.setObjectName("mastheadAction")
        bar.addWidget(self.launch_overlay)
        root.addWidget(masthead)

        content = QVBoxLayout()
        content.setContentsMargins(24, 22, 24, 18)
        content.setSpacing(16)
        root.addLayout(content, 1)
        top = QHBoxLayout()
        top.setSpacing(16)
        top.addWidget(self.recording_section(), 1)
        top.addWidget(self.room_section(), 1)
        content.addLayout(top, 1)

        outputs = QHBoxLayout()
        outputs.setSpacing(16)
        outputs.addWidget(self.tacview_section(), 1)
        outputs.addWidget(self.usb_section(), 1)
        content.addLayout(outputs)
        window.statusBar().setSizeGripEnabled(False)

    def recording_section(self):
        frame, layout = section("Recording")
        self.record_state = label("Stopped", "state")
        layout.addWidget(self.record_state)
        layout.addWidget(rule())

        self.acmi_path = QLineEdit()
        self.acmi_path.setPlaceholderText("Choose where to save ACMI files")
        self.acmi_select = button("Browse…")
        folder = label("ACMI folder")
        folder.setBuddy(self.acmi_path)
        layout.addWidget(folder)
        layout.addLayout(row(self.acmi_path, self.acmi_select))

        self.team = QComboBox()
        self.team.addItems(["Blue", "Red"])
        self.sample_rate = QSpinBox()
        self.sample_rate.setRange(2, 10)
        self.sample_rate.setValue(6)
        self.sample_rate.setSuffix(" Hz")
        settings = QGridLayout()
        settings.setHorizontalSpacing(16)
        settings.setVerticalSpacing(5)
        for column, (text, field) in enumerate((("Team", self.team), ("Sample rate", self.sample_rate))):
            name = label(text)
            name.setBuddy(field)
            settings.addWidget(name, 0, column)
            settings.addWidget(field, 1, column)
        layout.addLayout(settings)
        layout.addStretch()
        self.record = button("Start recording", primary=True)
        self.stop = button("Stop recording")
        layout.addLayout(row(self.record, self.stop, None))
        return frame

    def room_section(self):
        frame, layout = section("Private room")
        self.room_state = label("Not in a room", "state")
        layout.addWidget(self.room_state)
        layout.addWidget(rule())

        self.host_relay = button("Host room", primary=True)
        self.stop_relay = button("Stop hosting")
        self.copy_invite = button("Copy invite")
        layout.addLayout(row(self.host_relay, self.stop_relay, self.copy_invite, None))
        self.relay_state = label("The room stays open while this app is hosting.", "secondary")
        layout.addWidget(self.relay_state)
        layout.addWidget(rule())

        self.room_invite = QLineEdit()
        self.room_invite.setPlaceholderText("Paste invite link")
        self.room_invite.setAccessibleName("Private room invite")
        self.room_invite.setEchoMode(QLineEdit.Password)
        self.join_room = button("Join room")
        self.leave_room = button("Leave room")
        layout.addLayout(row(self.room_invite, self.join_room, self.leave_room))
        self.room_help = label("Join to receive tracks. Start recording to share yours.", "secondary")
        layout.addWidget(self.room_help)
        layout.addStretch()
        self.manage_players = button("Players…")
        self.relay_settings = button("Tunnel setup…")
        layout.addLayout(row(self.manage_players, None, self.relay_settings))

        return frame

    def tacview_section(self):
        frame, layout = section("Tacview")
        self.live_telem = QCheckBox("Stream live telemetry")
        self.live_telem_port = QSpinBox()
        self.live_telem_port.setRange(1, 65535)
        self.live_telem_port.setValue(TACVIEW_PORT)
        port = label("Port")
        port.setBuddy(self.live_telem_port)
        layout.addLayout(row(self.live_telem, None, port, self.live_telem_port))
        self.tacview_path = QLineEdit()
        self.tacview_path.setPlaceholderText("Tacview executable")
        self.tacview_path.setAccessibleName("Tacview executable")
        self.tacview_select = button("Browse…")
        self.launch_tacview_live = button("Open Tacview")
        layout.addLayout(row(self.tacview_path, self.tacview_select))
        self.tacview_state = label("Streaming off", "state")
        layout.addLayout(row(self.launch_tacview_live, self.tacview_state, None))
        return frame

    def usb_section(self):
        frame, layout = section("USB telemetry")
        self.live_usb = QCheckBox("Send to serial device")
        layout.addWidget(self.live_usb)
        self.usb_ports = QComboBox()
        self.usb_ports.setAccessibleName("Serial port")
        self.usb_ports.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.usb_baud = QComboBox()
        self.usb_baud.setAccessibleName("Baud rate")
        self.usb_baud.addItems([str(rate) for rate in (1200, 2400, 4800, 9600, 19200, 38400,
                                                     57600, 74880, 115200, 230400, 250000, 500000,
                                                     1000000, 2000000)])
        self.usb_baud.setCurrentText("115200")
        self.port_refresh = button("Refresh")
        layout.addLayout(row(self.usb_ports, self.usb_baud, self.port_refresh))
        self.manage_usb_fields = button("Select fields…")
        layout.addLayout(row(self.manage_usb_fields, None))
        return frame
