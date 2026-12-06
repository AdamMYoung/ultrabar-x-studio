# PyInstaller spec for Windows/macOS. Ticket K02 adds icons, signing and a macOS .app bundle.
from PyInstaller.utils.hooks import collect_entry_point

datas, hiddenimports = collect_entry_point("ultrabarx_studio.plugins")
# Qt Quick interface (ADR 0006): ship the QML files next to the code.
datas += [("../../src/ultrabarx_studio/ui/qml", "ultrabarx_studio/ui/qml")]

a = Analysis(
    ["../../src/ultrabarx_studio/ui/main.py"],
    datas=datas,
    hiddenimports=hiddenimports + ["keyring.backends"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="UltraBarXStudio", console=False)
