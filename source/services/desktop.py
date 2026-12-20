"""Persistence boundaries for a single Windows profile."""

import os
import sqlite3
import sys
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import win32crypt

from config import settings
from core.ai_client import AIClient, check_url
from database import repository as repo
from database.connection import initialize
from services.document_service import MAX_DOCUMENT_BYTES, extract
from services.export_service import subset, workbook


def home() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "TestGenAI"


def migrate(source: Path, target: Path) -> bool:
    """Copy a consistent SQLite snapshot without overwriting a destination."""
    if target.exists() or not source.is_file():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix("." + uuid4().hex)
    try:
        with (
            closing(
                sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
            ) as old,
            closing(sqlite3.connect(tmp)) as new,
        ):
            old.backup(new)
            if (
                new.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or new.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise ValueError("SQLite không toàn vẹn.")
            new.execute("SELECT email,password_hash FROM users LIMIT 0")
            new.execute("SELECT owner,name FROM projects LIMIT 0")
            new.executescript((settings.ROOT / "database/schema.sql").read_text("utf8"))
            new.execute("SELECT updated,description FROM projects LIMIT 0")
            new.execute(
                "SELECT name,config,active,owner FROM ai_configurations LIMIT 0"
            )
        tmp.rename(target)
        return True
    finally:
        tmp.unlink(missing_ok=True)


def prepare(source=None):
    if "TESTGEN_DB" not in os.environ:
        settings.DB = home() / "testgen.sqlite"
        root = (
            Path(sys.executable).parent
            if getattr(sys, "frozen", False)
            else settings.ROOT
        )
        candidates = (
            [source]
            if source
            else [
                p / "storage/database/testgen.sqlite"
                for p in (
                    [root, root.parent.parent] if root.parent.name == "dist" else [root]
                )
            ]
        )
        for f in candidates:
            if migrate(f, settings.DB):
                break
    initialize()


def vault(uid: int, name: str, url: str, key: str | None = None) -> str:
    """Bind the DPAPI blob to the Windows profile, account and endpoint."""
    with repo.connect() as db:
        salt = (
            db.execute("SELECT password_hash FROM users WHERE id=?", (uid,))
            .fetchone()[0]
            .split(":")[0]
        )
    digest = sha256(repr((uid, salt, name, url)).encode()).digest()
    path = settings.DB.parent / "credentials" / (digest.hex() + ".bin")
    if key:
        path.parent.mkdir(parents=True, exist_ok=True)
        blob = win32crypt.CryptProtectData(
            key.encode(), "TestGen AI", digest, None, None, 1
        )
        temp = path.with_suffix("." + uuid4().hex + ".tmp")
        try:
            temp.write_bytes(blob)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    if path.exists():
        try:
            return win32crypt.CryptUnprotectData(
                path.read_bytes(), digest, None, None, 1
            )[1].decode()
        except Exception:  # noqa: BLE001 - public boundary hides sensitive diagnostics
            raise ValueError(
                "Không đọc được khóa. Hãy nhập lại trong Cài đặt."
            ) from None
    return ""


def client(uid, name, config, key=""):
    url = check_url(config["base_url"])
    key = key or vault(uid, name, url)
    return AIClient(api_key=key, **{k: v for k, v in config.items() if k != "provider"})


def active(uid):
    for name, (cfg, on) in repo.configs(uid).items():
        if on:
            return client(uid, name, cfg)
    raise ValueError("Lưu cấu hình API trong Cài đặt trước.")


@contextmanager
def session(api: AIClient, report):
    """One connection pool per job, including cancellation and errors."""
    with closing(api):
        api.checkpoint = report
        yield api


def parse_files(paths, report):
    result = []
    for file in paths:
        path = Path(file)
        report("Document Parsing · " + path.name)
        size = path.stat().st_size
        if size > MAX_DOCUMENT_BYTES:
            raise ValueError("Tài liệu vượt 10 MB.")
        with path.open("rb") as stream:
            raw = stream.read(MAX_DOCUMENT_BYTES + 1)
        result.append((path.name, extract(path.name, raw), len(raw)))
        report("Đã đọc · " + path.name)
    return result


def export(path, data, choice, name, ref, report):
    report("Đang tạo workbook")
    scope = {"All Drafts": "draft", "Needs Review": "review"}.get(choice)
    if scope:
        data = subset(data, scope)
        choice = "Test Suite"
    raw = workbook(data, choice, name, ref)
    tmp = path.with_suffix("." + uuid4().hex + ".tmp")
    try:
        tmp.write_bytes(raw)
        report("Đang lưu Excel")
        tmp.replace(path)
        return path
    finally:
        tmp.unlink(missing_ok=True)


def import_legacy(source: Path) -> None:
    """Validate a private staging file before replacing an empty installation."""
    target = settings.DB
    if target.resolve() == source.resolve():
        raise ValueError("Chọn tệp SQLite khác.")
    staged = target.with_suffix("." + uuid4().hex + ".import")
    try:
        if not migrate(source, staged):
            raise ValueError("Không đọc được bản sao SQLite.")
        with repo.connect() as db:
            if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise ValueError("Chỉ nhập vào bản cài trống.")
        staged.replace(target)
    finally:
        staged.unlink(missing_ok=True)
