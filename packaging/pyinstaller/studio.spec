# PyInstaller spec for Windows/macOS. Ticket K02 still owes a macOS .app and a Windows installer.
import re
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_entry_point, copy_metadata

datas, hiddenimports = collect_entry_point("ultrabarx_studio.plugins")
# Qt Quick interface (ADR 0006): ship the QML files next to the code.
datas += [("../../src/ultrabarx_studio/ui/qml", "ultrabarx_studio/ui/qml")]
# Update verification (A05): Sigstore ships its trust root as data.
datas += collect_data_files("sigstore") + copy_metadata("sigstore")

a = Analysis(
    ["entry.py"],
    datas=datas,
    hiddenimports=hiddenimports + ["keyring.backends"],
)

# PyInstaller collects every Qt Quick module PySide6 ships. Studio imports only QtQuick with
# Controls, Layouts and Dialogs and brings its own style, so drop the rest. After changing this,
# open every page and both file dialogs in a frozen build: a missing module only fails there.
UNUSED_QT = re.compile(
    r"WebEngine|WebView|Qt6?3D|Quick3D|Graphs|Charts|DataVisualization|Multimedia|SpatialAudio"
    r"|VirtualKeyboard|Qt6?Pdf|QtQuick[\\/]Pdf|FluentWinUI3|Imagine|Material|Universal|StyleKit"
)


def needed(entries):
    return [e for e in entries if not ("Qt" in e[0] and UNUSED_QT.search(e[0]))]


a.binaries = needed(a.binaries)
a.datas = needed(a.datas)

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="UltraBarXStudio",
    console=False,
    # Linux executables carry no icon; scripts/make_icons.py regenerates these.
    icon={"win32": "icon.ico", "darwin": "icon.icns"}.get(sys.platform),
)
