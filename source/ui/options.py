from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDoubleSpinBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QSpinBox,
)

from config.settings import DEFAULT_MODEL, PROVIDERS
from database import repository as repo
from services.desktop import check_url, client, session, vault
from ui.widgets import box, button, combo, text


def preferences(win, layout):
    pid = win.pid
    opts = repo.preferences(win.uid, pid)
    line = box(layout, True)
    mode = combo(["Standard", "Detailed", "Essential"], opts["mode"])
    language = combo(["Vietnamese", "English"], opts["language"])
    date = QDateEdit(QDate.fromString(opts["reference_date"], "yyyy-MM-dd"))
    date.setCalendarPopup(True)
    date.setDisplayFormat("dd/MM/yyyy")
    for title, w in [
        ("Chế độ", mode),
        ("Ngôn ngữ", language),
        ("Ngày tham chiếu · VN", date),
    ]:
        text(line, title, "muted")
        line.addWidget(w, 1)
    outputs = box(layout, True)
    checks = []
    for name in ["Manual", "Automation", "UAT", "Test Plan", "Test Data"]:
        c = QCheckBox(name)
        c.setChecked(name in opts["outputs"])
        checks.append(c)
        outputs.addWidget(c)

    def save():
        values = {
            "mode": mode.currentText(),
            "language": language.currentText(),
            "reference_date": date.date().toString("yyyy-MM-dd"),
            "outputs": [c.text() for c in checks if c.isChecked()],
        }
        repo.preferences(win.uid, pid, values)
        win.statusBar().showMessage("Đã lưu cấu hình dự án.")
        return values

    button(outputs, "Lưu tùy chọn", lambda: win.guard(save))
    return save


def settings(win, layout):
    configs = repo.configs(win.uid)
    panel = box(layout, False, "panel", 18)
    bar = box(panel, True)
    text(bar, "Kết nối AI", "section")
    choose = combo(
        ["+ Cấu hình mới", *configs],
        next((n for n, (_, on) in configs.items() if on), None),
    )
    bar.addWidget(choose, 1)
    form = QFormLayout()
    panel.addLayout(form)
    name = QLineEdit()
    provider = combo(PROVIDERS)
    url = QLineEdit()
    secret = QLineEdit()
    secret.setEchoMode(QLineEdit.Password)
    model = combo([])
    model.setEditable(True)
    temp = QDoubleSpinBox()
    temp.setRange(0, 2)
    temp.setSingleStep(0.1)
    tokens = QSpinBox()
    tokens.setRange(64, 128000)
    timeout = QSpinBox()
    timeout.setRange(1, 600)
    for k, w in [
        ("Tên cấu hình", name),
        ("API Provider", provider),
        ("Base URL", url),
        ("API Key", secret),
        ("Model", model),
    ]:
        form.addRow(k, w)
    nums = box(panel, True)
    for k, w in [
        ("Temperature", temp),
        ("Max Tokens", tokens),
        ("Timeout (s)", timeout),
    ]:
        text(nums, k, "muted")
        nums.addWidget(w, 1)

    def changed(p):
        url.setText(PROVIDERS[p])
        model.clear()
        model.setEditText(DEFAULT_MODEL if p == "Custom" else "")

    provider.currentTextChanged.connect(changed)
    url.textChanged.connect(secret.clear)

    def load(reset=False):
        n = choose.currentText() if choose.currentIndex() else ""
        cfg = {} if reset or not n else configs[n][0]
        name.setText(n)
        provider.setCurrentText(cfg.get("provider", "Custom"))
        url.setText(cfg.get("base_url", PROVIDERS["Custom"]))
        secret.clear()
        model.clear()
        model.setEditText(cfg.get("model", DEFAULT_MODEL))
        temp.setValue(cfg.get("temperature", 0.2))
        tokens.setValue(cfg.get("max_tokens", 8192))
        timeout.setValue(cfg.get("timeout", 240))

    actions = box(panel, True)

    def parameters():
        n = name.text().strip()
        addr = check_url(url.text())
        cfg = {
            "provider": provider.currentText(),
            "base_url": addr,
            "model": model.currentText().strip(),
            "temperature": temp.value(),
            "max_tokens": tokens.value(),
            "timeout": timeout.value(),
        }
        return n, addr, cfg

    def perform(action):
        n, addr, cfg = parameters()
        key = secret.text().strip() or vault(win.uid, n, addr)
        if not key or (action != "models" and not cfg["model"]):
            raise ValueError("Cần API Key và model.")
        if len(key) >= 8 and any(key in x for x in (n, addr, cfg["model"])):
            raise ValueError("Không nhập khóa vào trường khác.")
        if action == "save":
            if not n or (n in configs and choose.currentText() != n):
                raise ValueError("Đặt tên cấu hình duy nhất.")
            if secret.text().strip():
                vault(win.uid, n, addr, key)
            repo.activate(win.uid, n, cfg)
            secret.clear()
            win.refresh("Đã lưu trên máy. Ứng dụng sẽ tự dùng cấu hình này khi mở lại.")
            return
        uid = win.uid

        def run(report):
            with session(client(uid, n, cfg, key), report) as api:
                return (
                    api.models()
                    if action == "models"
                    else api.chat("", "Xin chào!", probe=True)
                )

        win.start(
            run,
            lambda result: (
                model.addItems(result)
                if action == "models"
                else QMessageBox.information(win, "Kết nối", "Model đã phản hồi.")
            ),
        )

    for label, action in [
        ("Danh sách model", "models"),
        ("Test Connection", "probe"),
        ("Lưu và kích hoạt", "save"),
    ]:
        control = button(
            actions,
            label,
            lambda a=action: win.guard(lambda: perform(a)),
            "primary" if action == "save" else "",
        )
        if action == "save":
            save_button = control
    button(actions, "Mặc định", lambda: load(True))
    status = text(panel, "", "muted")
    stored = {}

    def state_changed():
        save_button.setEnabled(True)
        secret.setPlaceholderText("Nhập khóa để lưu trên máy")
        try:
            n, addr, cfg = parameters()
            previous, enabled = configs.get(n, ({}, False))
            if previous and (n, addr) not in stored:
                stored[n, addr] = bool(vault(win.uid, n, addr))
            saved = stored.get((n, addr), False)
        except ValueError as exc:
            status.setText(str(exc))
            return
        if saved:
            secret.setPlaceholderText(
                "••••••••    Đã lưu trên máy · Chỉ nhập khi đổi khóa"
            )
        if secret.text().strip():
            status.setText(
                "Khóa mới chưa lưu. Nhấn Lưu và kích hoạt để sử dụng khi mở lại."
            )
        elif not saved:
            status.setText("Chưa có khóa cho tên cấu hình và địa chỉ này.")
        elif enabled and cfg == previous:
            status.setText(
                "Đang sử dụng · Tự động dùng lại khi mở ứng dụng. Không cần lưu lại."
            )
            save_button.setEnabled(False)
        elif enabled:
            status.setText("Đã lưu khóa trên máy. Các thay đổi cấu hình chưa được lưu.")
        else:
            status.setText("Đã lưu khóa trên máy. Kích hoạt để dùng cấu hình này.")

    for signal in (
        name.textChanged,
        url.textChanged,
        secret.textChanged,
        provider.currentTextChanged,
        model.currentTextChanged,
        temp.valueChanged,
        tokens.valueChanged,
        timeout.valueChanged,
    ):
        signal.connect(state_changed)
    choose.currentIndexChanged.connect(lambda: load())
    load()
    state_changed()
    if win.pid:
        text(layout, "Tùy chọn dự án", "section")
        preferences(win, layout)
    layout.addStretch()
