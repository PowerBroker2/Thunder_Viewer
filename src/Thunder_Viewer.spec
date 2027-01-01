import os
from pathlib import Path

source = Path(SPECPATH)
cloudflared = Path(os.environ["THUNDER_BUILD_CLOUDFLARED"])

a = Analysis(
    [str(source / "Thunder_Viewer.py")],
    pathex=[str(source)],
    excludes=["PyQt5", "PyQt6", "PySide2"],
    module_collection_mode={"PySide6": "py", "shiboken6": "py"},
    datas=[(str(source / "CustomTextureList.xml"), "."), (str(cloudflared), ".")],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Thunder Viewer", console=False, upx=False)
bundle = COLLECT(exe, a.binaries, a.datas, upx=False, name="Thunder Viewer")
