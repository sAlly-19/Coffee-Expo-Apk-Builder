from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from coffe_expo_apk_builder.domain.models import BuildRun, RunStatus, utc_now


class HistoryStore:
    def __init__(self, database: Path) -> None:
        self.database = database
        self._active_ids: set[str] = set()
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS runs (attempt_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL)"
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_runs_started ON runs(started_at DESC)")
        self.reconcile_running()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a WAL SQLite connection wrapped in a transaction and close it on exit."""
        connection = sqlite3.connect(self.database, timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            with connection:
                yield connection
        finally:
            connection.close()

    def save(self, run: BuildRun) -> None:
        payload = json.dumps(run.to_record(), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO runs(attempt_id, started_at, status, payload) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(attempt_id) DO UPDATE SET status=excluded.status, payload=excluded.payload",
                (run.attempt_id, run.started_at, run.status.value, payload),
            )
        if run.status == RunStatus.RUNNING:
            self._active_ids.add(run.attempt_id)
        else:
            self._active_ids.discard(run.attempt_id)

    def list_runs(self, limit: int = 200) -> list[dict[str, Any]]:
        self.reconcile_running()
        with self._connect() as connection:
            rows = connection.execute("SELECT payload FROM runs ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def get_run(self, attempt_id: str) -> dict[str, Any] | None:
        self.reconcile_running()
        with self._connect() as connection:
            row = connection.execute("SELECT payload FROM runs WHERE attempt_id = ?", (attempt_id,)).fetchone()
        return json.loads(row["payload"]) if row else None

    def reconcile_running(self) -> None:
        with self._connect() as connection:
            rows = connection.execute("SELECT attempt_id, payload FROM runs WHERE status = ?", (RunStatus.RUNNING.value,)).fetchall()
            for row in rows:
                if row["attempt_id"] in self._active_ids:
                    continue
                payload = json.loads(row["payload"])
                process_id = payload.get("process_id")
                process_alive = False
                if process_id:
                    try:
                        os.kill(int(process_id), 0)
                        process_alive = True
                    except PermissionError:
                        process_alive = True
                    except (OSError, ValueError, ProcessLookupError):
                        process_alive = False
                if process_alive:
                    payload["error_summary"] = "O processo Gradle da sessão anterior ainda parece ativo; aguarde antes de iniciar outro build."
                else:
                    payload["status"] = RunStatus.INTERRUPTED.value
                    payload["ended_at"] = utc_now()
                    payload["error_summary"] = "A aplicação foi fechada antes desta tentativa terminar."
                connection.execute("UPDATE runs SET status = ?, payload = ? WHERE attempt_id = ?", (payload["status"], json.dumps(payload, ensure_ascii=False), row["attempt_id"]))
