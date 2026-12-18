"""Append-only audit trail. Every model reply, tool call, validation error and
guardrail override is written as one JSON line, so any decision can be
replayed and explained later."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AuditLog:
    def __init__(self, directory: Path | str | None, claim_label: str, **context: Any):
        self.run_id = uuid.uuid4().hex[:8]
        self.events: list[dict[str, Any]] = []
        self.path = None
        if directory is not None:
            directory = Path(directory)
            directory.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            self.path = directory / f"{stamp}_{claim_label}_{self.run_id}.jsonl"
        self.log("run_started", **context)

    def log(self, event: str, **data: Any) -> None:
        record = {"ts": datetime.now(timezone.utc).isoformat(), "run_id": self.run_id,
                  "event": event, **data}
        self.events.append(record)
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps(record, default=str) + "\n")
