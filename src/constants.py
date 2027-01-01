import os
import sys
from getpass import getuser


USERNAME     = getuser()
APP_DIR      = os.path.dirname(os.path.realpath(__file__))
if sys.platform == "win32":
    data_home = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
else:
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
USER_DATA_DIR = os.path.join(data_home, "ThunderViewer")
LOGS_DIR     = os.path.join(USER_DATA_DIR if getattr(sys, "frozen", False) else APP_DIR, "logs")
TEXTURES_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), r'Tacview\Data\Terrain\Textures')
XML_NAME     = 'CustomTextureList.xml'
TEXTURE_XML_TEMPLATE  = os.path.join(APP_DIR, XML_NAME)
TEXTURE_XML  = os.path.join(TEXTURES_DIR, XML_NAME)
TITLE_FORMAT = '{timestamp}_{user}.acmi'
ACMI_HEADER_TEXT = "FileType=text/acmi/tacview\nFileVersion=2.2\n0,ReferenceTime={reftime}Z\n"
ACMI_ENTRY   = {'T': '',
                'Throttle': 0,
                'RollControlInput': 0,
                'PitchControlInput': 0,
                'YawControlInput': 0,
                'IAS': 0,
                'TAS': 0,
                'FuelWeight': 0,
                'FuelVolume': 0,
                'Mach': 0,
                'AOA': 0,
                'LandingGear': 0,
                'Flaps': 0}
INITIAL_META = {'Slot': 0,
                'Importance': 1,
                'Parachute': 0,
                'DragChute': 0,
                'Disabled': 0,
                'Pilot': 0,
                'Name': '',
                'Type': '',
                'Color': None,
                'Callsign': None,
                'Coalition': None}


def acmi_text(value):
    return str(value).replace("\\", "\\\\").replace(",", "\\,").replace("\r", " ").replace("\n", " ")
