"""Live metric readings."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ultrabarx_studio.domain.models import MetricSample


class MetricsPage(QWidget):
    """One row per metric key, updated in place; percentages also get a bar."""

    def __init__(self) -> None:
        """Build the widgets."""
        super().__init__()
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([self.tr("Metric"), self.tr("Value"), ""])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAccessibleName(self.tr("Live metrics"))
        self._rows: dict[str, int] = {}
        QVBoxLayout(self).addWidget(self.table)

    def show_metrics(self, samples: tuple[MetricSample, ...]) -> None:
        """Update (or add) the rows for ``samples``."""
        for sample in samples:
            row = self._rows.get(sample.key)
            if row is None:
                row = self._rows[sample.key] = self.table.rowCount()
                self.table.insertRow(row)
                self.table.setItem(row, 0, QTableWidgetItem(sample.key))
                if sample.unit == "%":
                    bar = QProgressBar()
                    bar.setRange(0, 100)
                    bar.setAccessibleName(sample.key)
                    self.table.setCellWidget(row, 2, bar)
            self.table.setItem(row, 1, QTableWidgetItem(f"{sample.value:.1f}{sample.unit}"))
            bar = self.table.cellWidget(row, 2)
            if isinstance(bar, QProgressBar):
                bar.setValue(round(sample.value))
