"""Leave space for the themed editor border inside each table cell."""


def fit_editors(table):
    rows = table.verticalHeader()
    height = max(40, table.fontMetrics().height() + 22)
    rows.setMinimumSectionSize(height)
    rows.setDefaultSectionSize(height)
    table.setStyleSheet("""
        QTableWidget QComboBox, QTableWidget QAbstractSpinBox,
        QTableWidget > QWidget > QLineEdit {
            min-height: 0px; min-width: 0px; margin: 0px;
            padding: 2px 28px 2px 6px; border-radius: 4px;
        }
        QTableWidget QAbstractSpinBox::up-button,
        QTableWidget QAbstractSpinBox::down-button { subcontrol-origin: padding; }
        QTableWidget QCheckBox { padding-left: 14px; }
    """)
