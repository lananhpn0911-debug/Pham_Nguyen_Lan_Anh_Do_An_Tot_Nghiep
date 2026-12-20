from typing import get_args

from PySide6.QtCore import QAbstractTableModel, QSize, QSortFilterProxyModel, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from config.settings import ROOT
from models.records import MODELS
from services.export_service import label


def icon(index):
    return QIcon(str(ROOT / f"assets/{index}.svg"))


def box(parent=None, h=False, style="", pad=0, gap=10):
    w = QWidget()
    w.setObjectName(style)
    layout = (QHBoxLayout if h else QVBoxLayout)(w)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    if parent is not None:
        parent.addWidget(w)
    else:
        layout.owner = w
    return layout


def text(layout, s, style=""):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(str(s))
    w.setObjectName(style)
    layout.addWidget(w)
    return w


def button(layout, s, action, style="", idx=None):
    w = QPushButton(s)
    w.setObjectName(style)
    w.setCursor(Qt.PointingHandCursor)
    if idx is not None:
        w.setIcon(icon(idx))
        w.setIconSize(QSize(17, 17))
    w.clicked.connect(lambda: action())
    layout.addWidget(w)
    return w


def combo(values, current=None):
    w = QComboBox()
    w.addItems(list(values))
    if current is not None:
        w.setCurrentText(str(current))
    return w


def display(x):
    return (
        "\n".join(map(str, x))
        if isinstance(x, list)
        else str(x if x is not None else "null")
    )


class Model(QAbstractTableModel):
    def __init__(self, rows, fields, searchable=True):
        super().__init__()
        self.rows = rows
        self.fields = fields
        self.search = (
            [" ".join(map(display, r.values())).casefold() for r in rows]
            if searchable
            else []
        )

    def rowCount(self, parent=None):
        return len(self.rows)

    def columnCount(self, parent=None):
        return len(self.fields)

    def headerData(self, i, orientation, role):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            field = self.fields[i]
            return label(field) if field.isascii() and field.islower() else field

    def data(self, index, role):
        if index.isValid() and role in (Qt.DisplayRole, Qt.ToolTipRole):
            v = self.rows[index.row()].get(self.fields[index.column()], "")
            return v if isinstance(v, int) else display(v)


class Filter(QSortFilterProxyModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.term = ""
        self.filters = {}

    def filterAcceptsRow(self, i, parent):
        m = self.sourceModel()
        return (not self.term or self.term in m.search[i]) and all(
            not w.currentIndex() or str(m.rows[i][k]) == w.currentText()
            for k, w in self.filters.items()
        )


class Grid(QTableView):
    def __init__(self, layout, rows, fields=None, filters=(), search=True):
        super().__init__()
        self.source = Model(
            rows, fields or (list(rows[0]) if rows else ["Chưa có dữ liệu"]), search
        )
        self.proxy = Filter(self)
        self.proxy.setSourceModel(self.source)
        self.setModel(self.proxy)
        if search:
            bar = box(layout, True)
            self.query = QLineEdit()
            self.query.setPlaceholderText("Tìm ID hoặc nội dung…")
            self.query.setClearButtonEnabled(True)
            self.query.textChanged.connect(self.find)
            bar.addWidget(self.query, 2)
            for k in filters:
                w = combo([label(k), *sorted({str(r[k]) for r in rows})])
                w.setMinimumWidth(90)
                w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                w.currentIndexChanged.connect(self.refresh)
                self.proxy.filters[k] = w
                bar.addWidget(w, 1)
        self.setMinimumHeight(122)
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(36)
        self.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.setSortingEnabled(True)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        for i, k in enumerate(self.source.fields):
            self.setColumnWidth(
                i,
                min(
                    420,
                    max(
                        132,
                        len(k) * 9 + 36,
                        max(
                            (len(display(r.get(k, ""))) * 7 + 30 for r in rows[:30]),
                            default=120,
                        ),
                    ),
                ),
            )
        layout.addWidget(self, 1)
        if rows:
            self.selectRow(0)

    def refresh(self):
        self.proxy.invalidate()
        if self.proxy.rowCount():
            self.selectRow(0)

    def find(self, s):
        self.proxy.term = s.strip().casefold()
        self.refresh()

    def selected(self):
        idx = self.proxy.mapToSource(self.currentIndex())
        if not idx.isValid():
            raise ValueError("Chọn một dòng dữ liệu.")
        return self.source.rows[idx.row()]


def edit(parent, title, values, model=None, locked=()):
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.resize(720, min(640, 120 + len(values) * 100))
    l = QVBoxLayout(d)
    area = QScrollArea()
    area.setWidgetResizable(True)
    l.addWidget(area)
    page = QWidget()
    form = QFormLayout(page)
    area.setWidget(page)
    getters = {}
    for k, v in values.items():
        choices = get_args(MODELS[model].model_fields[k].annotation) if model else ()
        if k in locked:
            w = QLineEdit(display(v))
            w.setReadOnly(True)
            getters[k] = lambda x=v: x
        elif choices and all(isinstance(t, str) for t in choices):
            w = combo(choices, v)
            getters[k] = w.currentText
        elif k.endswith("_id") or k in (
            "Tên",
            "priority",
            "module",
            "test_type",
            "reference_date",
        ):
            w = QLineEdit(str(v))
            getters[k] = w.text
        else:
            w = QPlainTextEdit(display(v))
            w.setFixedHeight(85)
            getters[k] = w.toPlainText
            if k == "test_steps":
                getters[k] = lambda x=w: x.toPlainText().splitlines()
            if k == "value":
                null = QCheckBox("NULL")
                null.setChecked(v is None)
                form.addRow(null)
                getters[k] = lambda x=w, flag=null: (
                    None if flag.isChecked() else x.toPlainText()
                )
        form.addRow(label(k) if "_" in k else k, w)
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    l.addWidget(buttons)
    try:
        if d.exec():
            return {k: get() for k, get in getters.items()}
    finally:
        d.deleteLater()


def yes(w, msg):
    return (
        QMessageBox.question(
            w, "Xác nhận", msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        == QMessageBox.Yes
    )
