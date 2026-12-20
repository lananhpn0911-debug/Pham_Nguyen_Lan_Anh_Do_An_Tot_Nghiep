import json
from contextlib import contextmanager
from hashlib import sha256

from database.connection import connect
from models.records import LABELS, MODELS, PARENT, identity


def projects(uid: int) -> list[dict]:
    with connect() as db:
        return [
            dict(r)
            for r in db.execute(
                """SELECT p.*,
 (SELECT count(*) FROM documents WHERE project=p.id) docs,
 (SELECT count(*) FROM requirements WHERE project=p.id) reqs,
 (SELECT count(*) FROM test_scenarios WHERE project=p.id) scenarios,
 (SELECT count(*) FROM test_cases WHERE project=p.id) cases,
 (SELECT count(*) FROM test_cases WHERE project=p.id AND json_extract(payload,'$.review_status') IN ('Approved','Rejected')) reviewed
 FROM projects p WHERE owner=? ORDER BY updated DESC,id DESC""",
                (uid,),
            )
        ]


def project_edit(uid: int, name: str, description: str, pid=None, delete=False) -> int:
    if not name.strip():
        raise ValueError("Tên dự án không được để trống.")
    with connect() as db:
        if pid is None:
            pid = db.execute(
                "INSERT INTO projects(owner,name,description) VALUES(?,?,?)",
                (uid, name.strip(), description),
            ).lastrowid
            event(db, pid, "Tạo dự án")
        elif delete:
            db.execute("DELETE FROM projects WHERE owner=? AND id=?", (uid, pid))
        else:
            result = db.execute(
                "UPDATE projects SET name=?,description=? WHERE owner=? AND id=?",
                (name.strip(), description, uid, pid),
            )
            if result.rowcount:
                event(db, pid, "Sửa dự án")
        return pid


@contextmanager
def owned(uid: int, pid: int, write=False):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if not db.execute(
            "SELECT 1 FROM projects WHERE id=? AND owner=?", (pid, uid)
        ).fetchone():
            raise ValueError("Không tìm thấy dự án.")
        yield db


def event(db, pid: int, message: str):
    db.execute("UPDATE projects SET updated=CURRENT_TIMESTAMP WHERE id=?", (pid,))
    db.execute(
        "INSERT INTO generation_history(project,event) VALUES(?,?)", (pid, message)
    )


def history(uid: int, limit: int = -1) -> list[dict]:
    with connect() as db:
        return [
            dict(x)
            for x in db.execute(
                """
        SELECT h.created AS 'UTC', p.name AS 'Dự án', h.event AS 'Hoạt động'
        FROM generation_history h JOIN projects p ON h.project=p.id
        WHERE p.owner=? ORDER BY h.id DESC LIMIT ?""",
                (uid, limit),
            )
        ]


def upload(uid: int, pid: int, docs: list):
    with owned(uid, pid, True) as db:
        for name, content in docs:
            db.execute(
                "INSERT INTO documents(project,name,content,digest) VALUES(?,?,?,?)",
                (pid, name, content, sha256(content.encode()).hexdigest()),
            )
        event(db, pid, f"Thêm {len(docs)} tài liệu")


def snapshot(db, pid: int) -> dict:
    data = {
        t: [
            json.loads(r[0])
            for r in db.execute(
                f"SELECT payload FROM {t} WHERE project=? ORDER BY rowid", (pid,)
            )
        ]
        for t in MODELS
    }
    data["documents"] = [
        dict(r)
        for r in db.execute(
            "SELECT name,content FROM documents WHERE project=? ORDER BY id", (pid,)
        )
    ]
    return data


def read(uid: int, pid: int) -> dict:
    with owned(uid, pid) as db:
        return snapshot(db, pid)


def save(
    uid: int,
    pid: int,
    original: dict,
    changes: dict,
    action: str,
    *,
    run=None,
    quality=None,
):
    """Replace changed stages atomically and reject stale edits."""
    from core.validators import validate

    with owned(uid, pid, True) as db:
        if snapshot(db, pid) != original:
            raise ValueError("Dữ liệu đã thay đổi. Hãy tải lại trang.")
        data = original.copy()
        for table, rows in changes.items():
            data[table] = validate(table, rows, data, complete=False)
        for table in MODELS:
            if table not in changes:
                continue
            codes = {identity(table, r) for r in data[table]}
            for old in original[table]:
                code = identity(table, old)
                if code not in codes:
                    db.execute(
                        f"DELETE FROM {table} WHERE project=? AND code=?", (pid, code)
                    )
            existing = {identity(table, r): r for r in original[table]}
            for row in data[table]:
                if row == existing.get(identity(table, row)) and len(changes) == 1:
                    continue
                fields = {
                    "project": pid,
                    "code": identity(table, row),
                    "payload": json.dumps(row),
                }
                if table in PARENT:
                    fields["parent"] = identity(PARENT[table], row)
                db.execute(
                    f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)}) "
                    "ON CONFLICT(project,code) DO UPDATE SET "
                    + ",".join(f"{k}=excluded.{k}" for k in fields),
                    tuple(fields.values()),
                )
        if run:
            store_run(db, pid, run, snapshot(db, pid), quality)
        event(db, pid, action + " · " + ", ".join(LABELS[t] for t in changes))


def configs(uid: int) -> dict:
    with connect() as db:
        return {
            r["name"]: (json.loads(r["config"]), bool(r["active"]))
            for r in db.execute("SELECT * FROM ai_configurations WHERE owner=?", (uid,))
        }


def activate(uid: int, name: str, config: dict):
    safe = {
        k: config[k]
        for k in (
            "provider",
            "base_url",
            "model",
            "temperature",
            "max_tokens",
            "timeout",
        )
    }
    with connect() as db:
        db.execute("UPDATE ai_configurations SET active=0 WHERE owner=?", (uid,))
        db.execute(
            """INSERT INTO ai_configurations(owner,name,config,active) VALUES(?,?,?,1)
            ON CONFLICT(owner,name) DO UPDATE SET config=excluded.config,active=1""",
            (uid, name, json.dumps(safe)),
        )


def preferences(uid: int, pid: int, values=None) -> dict:
    from utils.date_utils import today

    with owned(uid, pid, values is not None) as db:
        if values is not None:
            db.execute(
                "INSERT OR REPLACE INTO project_options VALUES(?,?,?,?,?)",
                (
                    pid,
                    values["reference_date"],
                    values["language"],
                    values["mode"],
                    json.dumps(values["outputs"]),
                ),
            )
        row = db.execute(
            "SELECT * FROM project_options WHERE project=?", (pid,)
        ).fetchone()
        if not row:
            return {
                "reference_date": today().isoformat(),
                "language": "Vietnamese",
                "mode": "Standard",
                "outputs": ["Manual", "Automation", "UAT", "Test Data", "Test Plan"],
            }
        return {
            "reference_date": row["reference_date"],
            "language": row["language"],
            "mode": row["mode"],
            "outputs": json.loads(row["outputs"]),
        }


def digest(data):
    return sha256(
        json.dumps(
            {k: data[k] for k in [*MODELS, "documents"]},
            sort_keys=True,
            ensure_ascii=False,
        ).encode()
    ).hexdigest()


def start_run(uid, pid, model, options):
    import re
    from datetime import datetime
    from uuid import uuid4
    from zoneinfo import ZoneInfo

    from utils.date_utils import ZONE, calendar_context

    model = (
        model
        if isinstance(model, str) and not re.search("sk-|bearer", model, re.IGNORECASE)
        else "unknown"
    )
    meta = {
        "run_id": uuid4().hex,
        "started": datetime.now(ZoneInfo(ZONE)).isoformat(),
        "model": model,
        "reference_date": calendar_context(options.get("reference_date"))[
            "Reference Test Date"
        ],
        "timezone": ZONE,
        "mode": options.get("mode", "Standard"),
        "status": "running",
    }
    from config import settings

    if (
        options.get("_benchmark")
        and settings.DB.parent.name == options["_benchmark"]
        and re.fullmatch("[0-9a-f]{32}", options["_benchmark"])
    ):
        meta["run_id"] = options["_benchmark"]
    with owned(uid, pid, True) as db:
        db.execute(
            "INSERT INTO generation_runs(run_id,project,metadata) VALUES(?,?,?)",
            (meta["run_id"], pid, json.dumps(meta)),
        )
    return meta


def store_run(db, pid, meta, data=None, quality=None):
    db.execute(
        "INSERT OR REPLACE INTO generation_runs VALUES(?,?,?,?,?,?)",
        (
            meta["run_id"],
            pid,
            json.dumps(meta),
            digest(data) if data else None,
            json.dumps(data),
            json.dumps(quality),
        ),
    )


def current_run(uid, pid, data):
    with owned(uid, pid) as db:
        row = db.execute(
            "SELECT metadata,quality FROM generation_runs WHERE project=? AND digest=? ORDER BY rowid DESC LIMIT 1",
            (pid, digest(data)),
        ).fetchone()
    return (json.loads(row[0]), json.loads(row[1]) or {}) if row else ({}, {})


def distribution(uid: int) -> dict:
    with connect() as db:
        return dict(
            db.execute(
                """SELECT json_extract(c.payload,'$.test_type'),count(*)
        FROM test_cases c JOIN projects p ON p.id=c.project WHERE p.owner=? GROUP BY 1 ORDER BY 2 DESC""",
                (uid,),
            )
        )
