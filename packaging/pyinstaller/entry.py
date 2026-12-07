"""PyInstaller's start script.

It must only import and call: a module run as the script gets its ``__file__`` at the bundle
root, so the app would not find the QML files that sit next to it.
"""

from ultrabarx_studio.ui.qml_app import run

if __name__ == "__main__":
    run()
