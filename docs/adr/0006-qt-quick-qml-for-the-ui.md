# Use Qt Quick (QML) for the UI

**Status:** accepted. Supersedes [ADR 0001](0001-qt-for-the-ui.md).

## Decision

The UI is built with Qt Quick (QML) on PySide6 instead of QWidget. QML gives fluid animation, a perspective-rendered bar, container-relative scaling and a consistent custom-drawn look on Linux, macOS and Windows, which the design needs.

## Consequences

- Still PySide6 and still confined to `ui/` (import-linter contract unchanged). `Presenter` and the application layer do not change; QML talks to thin `QObject` view-models.
- The QWidget UI stayed until every page was ported, and has now been removed along with `Presenter`.
- Packaging must bundle the QML modules (Flatpak and PyInstaller).
