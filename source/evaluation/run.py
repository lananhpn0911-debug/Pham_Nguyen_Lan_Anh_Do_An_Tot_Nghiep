"""One explicit, isolated experiment per invocation."""

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, date, datetime
from urllib.parse import urlsplit
from uuid import uuid4

from config import settings
from core import agent
from core.ai_client import AIClient, check_url
from database import repository as repo
from database.connection import connect, initialize
from evaluation.baselines import direct
from evaluation.metrics.independent import (
    ROOT,
    SETS,
    adjudicate,
    catalog,
    digest,
    fingerprint,
    require_confirmation,
    sheets,
)
from services.manual_export import safe


class Recorder:
    def __init__(self, api, key):
        self.api = api
        self.key = key
        self.calls = []
        self.model = api.model
        self.temperature = api.temperature
        self.max_tokens = api.max_tokens
        api.on_response = self.capture

    @property
    def tokens(self):
        return self.api.tokens

    def capture(self, response):
        self.calls[-1]["response"] = response

    def chat(self, system, content):
        self.calls.append(
            {
                "index": len(self.calls) + 1,
                "prompt_hash": hashlib.sha256((system + content).encode()).hexdigest(),
            }
        )
        start = time.perf_counter()
        try:
            return self.api.chat(system, content).replace(self.key, "[REDACTED]")
        except ValueError:
            self.calls[-1]["failed"] = True
            raise
        finally:
            self.calls[-1]["seconds"] = time.perf_counter() - start


def proposed(client, folder, srs, ref):
    old = settings.DB
    settings.DB = folder / "run.sqlite"
    try:
        initialize()
        with connect() as db:
            db.execute(
                "INSERT INTO users(email,password_hash) VALUES(?,?)",
                ("experiment.invalid", "!"),
            )
        pid = repo.project_edit(1, "Manual evaluation", "")
        repo.upload(1, pid, [("SRS.md", srs)])
        options = {
            "mode": "Standard",
            "outputs": ["Manual"],
            "language": "Vietnamese",
            "cache": False,
            "review": True,
            "reference_date": ref,
            "_benchmark": folder.name,
        }
        q = agent.run(
            client, 1, pid, agent.FLOW, repo.read(1, pid), lambda _: None, options
        )
        rows = repo.read(1, pid)
        if not rows["test_cases"] or not q.get("conditions"):
            raise ValueError("Incomplete workflow")
        meta, _ = repo.current_run(1, pid, rows)
        return rows["test_cases"], {
            "workflow": rows,
            "quality": q,
            "stages": meta["stages"],
        }
    finally:
        settings.DB = old


def execute(name, method, ref, api, key, url, root, approval):
    rid = uuid4().hex
    folder = root / rid
    folder.mkdir(parents=True, exist_ok=False)
    source = ROOT / "datasets" / name / "SRS.md"
    srs = source.read_text("utf8")
    if (
        not key
        or key in api.model
        or key in srs
        or key in url
        or check_url(url) != url
        or urlsplit(url).path.rstrip("/") not in {"", "/v1"}
    ):
        raise ValueError("Secret in input")
    client = Recorder(api, key)
    paths = (
        [ROOT / "baselines/direct.py"]
        if method == "A"
        else [
            *sorted((settings.ROOT / "prompts").glob("*.txt")),
            settings.ROOT / "core/agent.py",
            settings.ROOT / "services/compact.py",
        ]
    )
    prompt_hash = hashlib.sha256("".join(digest(p) for p in paths).encode()).hexdigest()
    meta = {
        "run_id": rid,
        "dataset": name,
        "method": method,
        "dataset_hash": approval["sha256"],
        "srs_hash": digest(source),
        "model": api.model,
        "base_url": url,
        "temperature": api.temperature,
        "max_tokens": api.max_tokens,
        "timeout_seconds": 240,
        "max_retries": 0,
        "thinking_disabled": api.model == "deepseek-v4.1-flash-free",
        "reference_date": ref,
        "mode": "Standard",
        "scope": "Manual",
        "cache": False,
        "application_version": (settings.ROOT / "VERSION").read_text().strip(),
        "prompt_version": prompt_hash,
        "started": datetime.now(UTC).isoformat(),
        "status": "failed",
    }

    def save(file, value):
        def scrub(v):
            if isinstance(v, str):
                return safe(v.replace(key, "[REDACTED]"))
            if isinstance(v, dict):
                return {
                    scrub(k): scrub(item)
                    for k, item in v.items()
                    if k.lower() not in {"api_key", "authorization", "x-api-key"}
                }
            if isinstance(v, list):
                return [scrub(item) for item in v]
            return v

        with (folder / file).open("x", encoding="utf8") as f:
            json.dump(scrub(value), f, ensure_ascii=False, indent=2)

    start = time.perf_counter()
    try:
        if method == "A":
            rows, details = direct.run(client, srs, ref), {}
        else:
            rows, details = proposed(client, folder, srs, ref)
        meta["seconds"] = time.perf_counter() - start
        save("processed.json", rows)
        save("details.json", details)
        save("review.json", {"reviewer": "", "rows": sheets(rows)})
        meta.update(
            status="completed", case_count=len(rows), evaluation_status="pending"
        )
    except Exception:  # noqa: BLE001 - UI/CLI boundary must not expose provider exceptions
        meta["seconds"] = time.perf_counter() - start
    finally:
        meta["api_calls"] = len(client.calls)
        meta["tokens"] = client.tokens
        meta["usage_complete"] = all(
            isinstance(
                (x.get("response", {}).get("usage") or {}).get("total_tokens"), int
            )
            for x in client.calls
        )
        save("metadata.json", meta)
        save("raw.json", client.calls)
    return folder, meta["status"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=SETS)
    parser.add_argument("--method", choices=["A", "B"])
    parser.add_argument("--date", default="2026-12-18")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--score", type=str)
    args = parser.parse_args()
    if args.score:
        if len(args.score) != 32 or not args.score.isalnum() or args.live:
            raise ValueError("Run ID")
        adjudicate(ROOT / "results" / args.score)
        return
    if not args.dataset:
        parser.error("--dataset required")
    print(
        args.dataset,
        {k: len(v) for k, v in catalog(args.dataset).items()},
        fingerprint(args.dataset),
    )
    if not args.live:
        return
    if not args.method:
        parser.error("--method required")
    approval = require_confirmation(args.dataset)
    ref = date.fromisoformat(args.date).isoformat()
    key = os.environ["AI_API_KEY"]
    url = check_url(os.environ["AI_BASE_URL"])
    if key in url or urlsplit(url).path.rstrip("/") not in {"", "/v1"}:
        raise ValueError("Endpoint")
    api = AIClient(key, url, os.environ["AI_MODEL"], 0.2, 16384, 240)
    path, status = execute(
        args.dataset, args.method, ref, api, key, url, ROOT / "results", approval
    )
    print(path.name, status)
    if status != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - UI/CLI boundary must not expose provider exceptions
        raise SystemExit(
            "Không thể chạy. Kiểm tra xác nhận, cấu hình, dữ liệu và Run ID."
        ) from None
