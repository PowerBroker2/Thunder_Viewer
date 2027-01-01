import os
import struct
import logging
import math
from pathlib import Path
from threading import Event
from time import monotonic
import datetime as dt
import requests
from PySide6.QtCore import QThread, Signal
from WarThunder import general, telemetry, mapinfo
from pySerialTransfer import pySerialTransfer as transfer
from constants import USERNAME, TEXTURES_DIR
from constants import TEXTURE_XML_TEMPLATE, TEXTURE_XML, TITLE_FORMAT
from constants import ACMI_ENTRY, INITIAL_META, ACMI_HEADER_TEXT, acmi_text


def number(data, key, default=0.0):
    try:
        value = float(data.get(key, default))
        return value if math.isfinite(value) else default
    except (TypeError, ValueError, OverflowError):
        return default


def geographic_position(grid, northing, easting, altitude):
    # The current WarThunder map API exposes a local plane in meters.
    # Without surveyed coordinates, place that plane at a synthetic origin.
    if "ULHC_lat" in grid and "ULHC_lon" in grid:
        northing -= grid["map_max"][1] + grid["grid_zero"][1]
        easting -= grid["map_min"][0] + grid["grid_zero"][0]
    return mapinfo.ned_to_lla(northing, easting, -altitude,
                              grid.get("ULHC_lat", 0.0), grid.get("ULHC_lon", 0.0))


USB_FIELDS = (
    ("Roll Angle", "roll", "f"),
    ("Pitch Angle", "pitch", "f"),
    ("Heading", "heading", "H"),
    ("Altitude (meters)", "altitude", "H"),
    ("Airspeed (km/h)", "IAS", "H"),
    ("Latitude (dd)", "lat", "f"),
    ("Longitude (dd)", "lon", "f"),
    ("Flap State", "flapState", "B"),
    ("Gear State", "gearState", "B"),
)


class RecordingMapInfo(mapinfo.MapInfo):
    def download_files(self):
        # TelemInterface calls parse_meta after this hook. Recording needs the
        # coordinates, so keep map image I/O out of the sample loop.
        self.map_valid = False
        info = requests.get(mapinfo.URL_MAP_INFO, timeout=mapinfo.REQUEST_TIMEOUT)
        objects = requests.get(mapinfo.URL_MAP_OBJ, timeout=mapinfo.REQUEST_TIMEOUT)
        info.raise_for_status()
        objects.raise_for_status()
        self.info = info.json()
        self.obj = objects.json()
        if not isinstance(self.info, dict) or not isinstance(self.obj, list):
            return False
        self.grid_info = dict(self.info, name=self.info.get("map_generation", "DynamicMap"))
        self.map_valid = True
        return True


class RecordThread(QThread):
    send_stream_data = Signal(str)
    send_overlay_data = Signal(dict)
    send_remote_sample = Signal(dict)
    ready = Signal()
    failed = Signal(str)
    warning = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.log_dir = Path(parent.ui.acmi_path.text())
        self.usb_enable = parent.ui.live_usb.isChecked()
        self.usb_port = parent.ui.usb_ports.currentText()
        self.usb_baud = int(parent.ui.usb_baud.currentText()) if self.usb_enable else 0
        self.usb_fields = tuple(item.text() for item in parent.UsbManager_ui.usb_fields.selectedItems())
        self.team = not parent.ui.team.currentIndex()
        self.sample_period = 1.0 / parent.ui.sample_rate.value()
        self.stop_event = Event()
        self.log = None
        self.transfer = None
        self.texture_checked = False

    def stop(self):
        self.stop_event.set()

    def send_usb_telem(self, basic):
        if self.transfer is None:
            return
        packet = bytearray()
        for label, key, fmt in USB_FIELDS:
            if self.usb_fields and label not in self.usb_fields:
                continue
            value = number(basic, key)
            if fmt == "H":
                value = max(0, min(65535, int(value)))
            elif fmt == "B":
                value = int(value >= 100)
            packet.extend(struct.pack("<" + fmt, value))
        size = self.transfer.tx_struct_obj(packet)
        if size != len(packet) or not self.transfer.send(size):
            self.warning.emit("USB write failed. Local recording is still active.")
            self.close_usb()

    def close_usb(self):
        if self.transfer is not None:
            try:
                self.transfer.close()
            finally:
                self.transfer = None

    def save_texture_files(self):
        '''
        Description:
        ------------
        Add current War Thunder match map to Tacview's custom terrain textures.
        This allows the map to be displayed on Tacview's Globe during replays
        and streams
        '''
        map_name = self.telem.map_info.grid_info['name']
        
        if 'ULHC_lat' in self.telem.map_info.grid_info and 'ULHC_lon' in self.telem.map_info.grid_info:
            grid = self.telem.map_info.grid_info
            map_width = grid['map_max'][0] - grid['map_min'][0]
            map_height = grid['map_max'][1] - grid['map_min'][1]
            image_name = '{}.jpg'.format(map_name)
            
            ULHC_lon = self.telem.map_info.grid_info['ULHC_lon']
            ULHC_lat = self.telem.map_info.grid_info['ULHC_lat']
            
            URHC_lat, URHC_lon, _ = mapinfo.ned_to_lla(0, map_width, 0, ULHC_lat, ULHC_lon)
            LLHC_lat, LLHC_lon, _ = mapinfo.ned_to_lla(-map_height, 0, 0, ULHC_lat, ULHC_lon)
            LRHC_lat, LRHC_lon, _ = mapinfo.ned_to_lla(-map_height, map_width, 0, ULHC_lat, ULHC_lon)

            if Path(image_name).name == image_name and not (Path(TEXTURES_DIR) / image_name).exists():
                image = requests.get(mapinfo.URL_MAP_IMG, timeout=mapinfo.REQUEST_TIMEOUT)
                image.raise_for_status()
                with open(TEXTURE_XML_TEMPLATE, 'r') as template:
                    contents = template.read()
                
                new_contents = contents.format(filename=image_name,
                                               LLHC_lon=LLHC_lon,
                                               LLHC_lat=LLHC_lat,
                                               LRHC_lon=LRHC_lon,
                                               LRHC_lat=LRHC_lat,
                                               URHC_lon=URHC_lon,
                                               URHC_lat=URHC_lat,
                                               ULHC_lon=ULHC_lon,
                                               ULHC_lat=ULHC_lat)
                
                if os.path.exists(TEXTURE_XML):
                    with open(TEXTURE_XML, 'r') as text_xml:
                        current_contents = text_xml.read()
                    
                    if current_contents:
                        if '\t</CustomTextureList>' in current_contents:
                            current_contents = current_contents.split('\t</CustomTextureList>')[0] + new_contents.split('<CustomTextureList>')[1]
                        
                            with open(TEXTURE_XML, 'w') as outFile:
                                outFile.write(current_contents)
                        
                        else:
                            with open(TEXTURE_XML, 'w') as outFile:
                                outFile.write(new_contents)
                        
                    else:
                        with open(TEXTURE_XML, 'w') as outFile:
                            outFile.write(new_contents)
                
                else:
                    with open(TEXTURE_XML, 'w') as outFile:
                        outFile.write(new_contents)
                
                (Path(TEXTURES_DIR) / image_name).write_bytes(image.content)
    
    def setup_log(self, grid):
        local_time = dt.datetime.now()
        self.reference_time = dt.datetime.utcnow()
        self.started_at = monotonic()
        title = TITLE_FORMAT.format(timestamp=local_time.strftime("%Y_%m_%d_%H_%M_%S_%f"), user=USERNAME)
        self.log = (self.log_dir / title).open("x", encoding="utf-8-sig")
        self.log.write(ACMI_HEADER_TEXT.format(reftime=self.reference_time.isoformat()))
        metadata = {
            "DataSource": f"War Thunder v{general.get_version()}",
            "DataRecorder": "Thunder Viewer",
            "Author": USERNAME,
            "Title": grid.get("name", "Unknown map"),
        }
        if "ULHC_lat" not in grid or "ULHC_lon" not in grid:
            metadata["Comments"] = "Local map coordinates projected from a synthetic origin"
        self.log.writelines(f"0,{key}={acmi_text(value)}\n" for key, value in metadata.items())
        self.metadata_pending = True
        self.texture_checked = False

    def close_log(self):
        if self.log is not None:
            try:
                self.log.close()
            finally:
                self.log = None

    def process_player_data(self):
        valid = self.telem.get_telemetry()
        maps = self.telem.map_info
        player_missing = maps.map_valid and not maps.player_found
        if not valid or not maps.map_valid or player_missing:
            if player_missing or self.telem.status in (
                telemetry.IN_MENU, telemetry.NO_MISSION, telemetry.WT_NOT_RUNNING,
            ):
                self.close_log()
            return

        basic = dict(self.telem.basic_telemetry)
        full = dict(self.telem.full_telemetry)
        altitude = number(basic, "altitude")
        lat, lon, _ = geographic_position(maps.grid_info, maps.player_ned_n, maps.player_ned_e, altitude)
        basic.update(lat=lat, lon=lon)
        full.update(lat=lat, lon=lon)
        if self.log is None:
            self.setup_log(maps.grid_info)

        roll = number(full, "aviahorizon_roll")
        pitch = number(full, "aviahorizon_pitch")
        heading = number(basic, "heading")
        entry = dict(ACMI_ENTRY)
        entry.update(
            T=f"{lon:.9f}|{lat:.9f}|{altitude:.2f}|{roll:.1f}|{pitch:.1f}|{heading:.1f}",
            Throttle=number(full, "throttle 1, %") / 100,
            RollControlInput=number(full, "stick_ailerons"),
            PitchControlInput=number(full, "stick_elevator"),
            YawControlInput=number(full, "pedals1"),
            IAS=number(basic, "IAS"),
            TAS=number(basic, "TAS"),
            FuelWeight=number(full, "Mfuel, kg"),
            Mach=number(full, "M"),
            AOA=number(full, "AoA, deg"),
            LandingGear=number(basic, "gearState", 100) / 100,
            Flaps=number(basic, "flapState") / 100,
        )
        capacity = number(full, "Mfuel0, kg")
        entry["FuelVolume"] = entry["FuelWeight"] / capacity if capacity > 0 else 0
        metadata = dict(INITIAL_META, Name=basic.get("airframe") or "Unknown aircraft",
                        Type="Air+FixedWing", Coalition="Blue_Team" if self.team else "Red_Team",
                        Color="Blue" if self.team else "Red")
        if self.metadata_pending:
            entry.update(metadata)
            self.metadata_pending = False
            live_metadata = ""
        else:
            live_metadata = "".join(f",{key}={acmi_text(value)}"
                                    for key, value in metadata.items() if value is not None)

        properties = ",".join(f"{key}={acmi_text(value)}" for key, value in entry.items() if value is not None)
        line = f"#{monotonic() - self.started_at:.3f}\n1,{properties}\n"
        self.log.write(line)
        self.send_overlay_data.emit(full)
        # A live client may connect after the first recorded frame.
        self.send_stream_data.emit(line.rstrip("\n") + live_metadata + "\n")
        self.send_remote_sample.emit({
            "name": USERNAME[:64],
            "aircraft": (basic.get("airframe") or "Unknown aircraft")[:64],
            "position": [lon, lat, altitude, roll, pitch, heading],
        })
        self.send_usb_telem(basic)
        if not self.texture_checked and os.path.isdir(TEXTURES_DIR):
            self.texture_checked = True
            try:
                self.save_texture_files()
            except (OSError, KeyError, ValueError, requests.RequestException) as exc:
                self.warning.emit(f"Tacview texture could not be saved: {exc}")

    def run(self):
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            self.telem = telemetry.TelemInterface()
            self.telem.map_info = RecordingMapInfo()
            if self.usb_enable:
                try:
                    self.transfer = transfer.SerialTransfer(
                        self.usb_port, self.usb_baud, write_timeout=0.25,
                    )
                except (transfer.InvalidSerialPort, OSError) as exc:
                    self.warning.emit(f"USB setup failed: {exc}")
            self.ready.emit()
            while not self.stop_event.is_set():
                next_sample = monotonic() + self.sample_period
                self.process_player_data()
                self.stop_event.wait(max(0, next_sample - monotonic()))
        except Exception as exc:
            logging.exception("Recording failed")
            self.failed.emit(f"Recording failed: {exc}")
        finally:
            for cleanup in (self.close_log, self.close_usb):
                try:
                    cleanup()
                except Exception as exc:
                    logging.exception("Recording cleanup failed")
                    self.failed.emit(f"Recording cleanup failed: {exc}")
