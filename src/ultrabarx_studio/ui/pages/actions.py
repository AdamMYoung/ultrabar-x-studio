"""Run any registered action by hand (also the base for the bindings editor, ticket U06)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ActionsPage(QWidget):
    """Pick an action, type ``key=value`` parameters, press Run."""

    def __init__(self) -> None:
        """Build the widgets."""
        super().__init__()
        self.action = QComboBox()
        self.action.setAccessibleName(self.tr("Action"))
        self.params = QLineEdit()
        self.params.setPlaceholderText(self.tr("key=value key2=value2"))
        self.params.setAccessibleName(self.tr("Parameters"))
        self.run_button = QPushButton(self.tr("Run"))
        self.result = QLabel("")
        self.result.setAccessibleName(self.tr("Result"))
        form = QFormLayout()
        form.addRow(self.tr("Action"), self.action)
        form.addRow(self.tr("Parameters"), self.params)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.run_button)
        layout.addWidget(self.result)
        layout.addStretch()

    def show_actions(self, actions: list[tuple[str, str]]) -> None:
        """Fill the picker with ``(id, title)`` pairs."""
        self.action.clear()
        for action_id, title in actions:
            self.action.addItem(f"{title} ({action_id})", action_id)
        self.run_button.setEnabled(bool(actions))

    def selected_action(self) -> str | None:
        """The chosen action id, if any."""
        data = self.action.currentData()
        return data if isinstance(data, str) else None

    def show_result(self, text: str) -> None:
        """Display the outcome of the last run."""
        self.result.setText(text)
