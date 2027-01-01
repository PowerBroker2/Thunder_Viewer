# Dependency licenses

Thunder Viewer source is [MIT licensed](../LICENSE). The portable ZIP includes third-party binaries and notices. Those components retain their respective licenses.

| Component | Terms used in the build |
| --- | --- |
| PySide6 Essentials, Shiboken, and the bundled Qt libraries | LGPLv3. The Windows package keeps the bindings and Qt shared libraries outside the executable. See [Qt for Python licensing](https://doc.qt.io/qtforpython-6/licenses.html) and [Qt's open-source obligations](https://www.qt.io/development/open-source-lgpl-obligations). |
| WarThunder 2.4.0 | [MIT](../licenses/WarThunder-MIT.txt), authorized by the upstream rights holder. The original PyPI wheel predates the included license notice. |
| pySerialTransfer and pySerial | [MIT](https://github.com/PowerBroker2/pySerialTransfer/blob/master/LICENSE) and [BSD-3-Clause](https://github.com/pyserial/pyserial/blob/v3.5/LICENSE.txt), respectively. |
| WebSockets and cryptography | BSD-3-Clause and Apache-2.0 or BSD-3-Clause, respectively. |
| cloudflared | [Apache-2.0](https://github.com/cloudflare/cloudflared/blob/2026.12.2/LICENSE). The pinned upstream executable is included unchanged. |
| CPython and PyInstaller | Python Software Foundation license and the [PyInstaller bootloader exception](https://pyinstaller.org/en/stable/license.html), respectively. |
| Other Python dependencies | Installed versions are listed in `Third-party/Build-environment.txt`. The ZIP includes available wheel notices, including Requests (Apache-2.0), Pillow (MIT-CMU), simplejson (MIT or AFL-2.1), certifi (MPL-2.0), and NumPy (BSD with bundled-library notices). Unmodified certifi source is available through its [PyPI release files](https://pypi.org/project/certifi/#files). |

## Replacing Qt components

Keep a backup of the extracted viewer directory and close the app. To use a modified, ABI-compatible Qt or PySide6 build, replace the corresponding files under `_internal/PySide6` and `_internal/shiboken6`. Keep the same architecture, Python ABI, and Qt version. Preserve plugin paths such as `_internal/PySide6/plugins/platforms` and replace related DLLs as a compatible set. Launch the viewer from that directory to check the replacement. The included viewer source and build script also let you rebuild against locally modified dependencies.

The ZIP includes [LGPLv3](../licenses/LGPL-3.0.txt) and [GPLv3](../licenses/GPL-3.0.txt) text and exact-version Qt and PySide6 source links under `Third-party/Sources.txt`. Upstream notices for the Qt binary libraries are available in the [Qt licensing documentation](https://doc.qt.io/qt-6/licenses-used-in-qt.html).
