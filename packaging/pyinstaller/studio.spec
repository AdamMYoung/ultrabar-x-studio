# PyInstaller spec for Windows/macOS. Ticket K02 adds icons, signing and a macOS .app bundle.
from PyInstaller.utils.hooks import collect_data_files, collect_entry_point, copy_metadata

datas, hiddenimports = collect_entry_point("ultrabarx_studio.plugins")
# Qt Quick interface (ADR 0006): ship the QML files next to the code.
datas += [("../../src/ultrabarx_studio/ui/qml", "ultrabarx_studio/ui/qml")]
# Update verification (A05): Sigstore ships its trust root as data.
datas += collect_data_files("sigstore") + copy_metadata("sigstore")

a = Analysis(
    ["../../src/ultrabarx_studio/ui/main.py"],
    datas=datas,
    hiddenimports=hiddenimports + ["keyring.backends"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="UltraBarXStudio", console=False)
