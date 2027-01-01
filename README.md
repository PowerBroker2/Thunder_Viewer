![Original Thunder Viewer logo](docs/logo.png)

# Thunder Viewer

Record live War Thunder telemetry to ACMI, view the flight in Tacview, or share tracks with a squad in an encrypted room. Thunder Viewer reads the data War Thunder exposes on localhost. Recording, the in-game telemetry overlay, and USB serial output can be used without Tacview.

![Current Windows dashboard showing Recording, Private room, Tacview, and USB telemetry](docs/dashboard.png)

## Getting started

### Windows ZIP

Download `Thunder-Viewer-Windows-x64.zip`, extract the whole archive, and open **Thunder Viewer.exe**. Keep the **_internal** folder alongside it. The package includes Python, cloudflared, and a [two-computer test guide](src/Windows-Test-Guide.txt).

### Ubuntu package

On Ubuntu 22.04 or newer (amd64), download `Thunder-Viewer-Ubuntu-amd64.deb` and open it in the package installer, or install it with `sudo apt install ./Thunder-Viewer-Ubuntu-amd64.deb`. Open **Thunder Viewer** from Applications. The package includes cloudflared for hosting. Live viewing in Tacview's Windows application is documented below.

Download both current packages from [GitHub Releases](https://github.com/PowerBroker2/Thunder_Viewer/releases).

### Run from source

Install Python 3.10 or newer, then run **src/setup.bat** once to create the project's virtual environment. Double-click **src/run.bat** to open Thunder Viewer. If you launch from an IDE, select `.venv/Scripts/python.exe`.

## Record and view a flight

1. Choose an **ACMI folder**, enter a flight in War Thunder, and click **Start recording**. The viewer waits for live match telemetry.
2. Click **Stop recording** to finish the file. Open the resulting `.acmi` in [Tacview](https://www.tacview.net/download/latest/en/).
3. For live viewing, enable **Stream live telemetry**. In Tacview Advanced, open **Recording → Real-Time Telemetry** and connect to **127.0.0.1** on the port shown in Thunder Viewer. The default is **42674** and the password field stays blank. **Tacview connected** confirms the handshake. [Tacview protocol and requirements](https://raia-software-inc.gitbook.io/tacview/technical-documentation/real-time-telemetry-public-protocol)

Use **Open overlay** for a configurable on-screen readout. For USB output, enable **Send to serial device**, choose the COM port and baud rate, and use **Select fields** if your device expects a subset. The [example Arduino sketch](example_arduino_sketch/example_arduino_sketch.ino) expects the full payload at 115200 baud.

When the game supplies local map coordinates without a geographic origin, Thunder Viewer labels the ACMI's synthetic origin. Relative tracks remain useful for replay, while geographic placement is approximate.

## Share telemetry with a squad

![Private Room panel in an example hosted session, with Copy invite and Stop hosting available](docs/private-room.png)

1. On the host's computer, choose **Host room**, wait for the tunnel to open, and choose **Copy invite**. Share the invite privately. The Windows ZIP bundles cloudflared. Source users can select the official executable in **Tunnel setup**. [Cloudflared downloads](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/)
2. On the other computer, paste the link into **Private room** and choose **Join room**. Both viewers should report a connection. The viewers connect outbound, so players can use separate internet connections without router port forwarding.
3. Start recording on each computer that should **send** telemetry. Joining alone is enough to **receive** tracks, which are stored under `remote` in the chosen ACMI folder.
4. Choose **Stop hosting** to close the room. Exiting the host app also ends hosting. The next session gets a fresh invite and address. Disposable rooms use Cloudflare Quick Tunnels, which have no uptime guarantee. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

```mermaid
flowchart LR
    Game[War Thunder localhost] --> Viewer[Thunder Viewer]
    Viewer --> Replay[ACMI recording]
    Viewer --> Tacview[Local Tacview live view]
    Viewer --> Serial[USB serial device]
    Viewer <-->|Encrypted frames over outbound WSS| Relay[Room relay]
    Teammate[Teammate's Thunder Viewer] <-->|Encrypted frames over outbound WSS| Relay
```

The invite contains both room access and a separate encryption key. The relay forwards ciphertext and can observe traffic timing. Viewers with the full invite can decrypt tracks and save the resulting ACMI locally. Display names are self-reported. For a fixed public hostname and an independently hosted relay, see the [always-on relay guide](docs/relay-hosting.md).

## Build and test

After running **src/setup.bat**, run these commands from the repository root on Windows x64.

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.22.3
.\src\build.bat -Python "$PWD\.venv\Scripts\python.exe"
```

The build verifies and bundles its pinned cloudflared release. It writes `dist/Thunder-Viewer-Windows-x64.zip` and a SHA-256 checksum. Share the entire ZIP so the executable keeps its runtime files, test guide, source, and license notices together.

On Ubuntu 22.04 amd64, install the Python requirements and PyInstaller in a build environment, then run `THUNDER_BUILD_PYTHON=/path/to/venv/bin/python bash src/build-ubuntu.sh 0.4.0`. This creates the `.deb` and a checksum in `dist`.

Run the automated tests from the repository root.

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

## License

Thunder Viewer source is available under the [MIT License](LICENSE). Builds use the PySide6 Essentials Qt bindings under LGPLv3. Dependencies retain their own licenses. See [dependency licenses and distribution status](docs/dependency-licenses.md).
