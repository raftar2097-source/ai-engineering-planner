"""Content-addressed caching of generated plans.

Cache key is sha256(pdf_bytes || model_id || sorted prompt versions). Folding the
model id and prompt versions into the key (not just the PDF hash) matters: the same
PDF run against a different model, or after a prompt template is edited, must produce
a fresh plan rather than silently serving a stale cached one.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

from app.core.schemas import Plan
from app.settings import settings


def hash_pdf(pdf_bytes: bytes) -> str:
    return hashlib.sha256(pdf_bytes).hexdigest()


def compute_cache_key(pdf_bytes: bytes, model: str, prompt_versions: dict[str, str]) -> str:
    h = hashlib.sha256()
    h.update(pdf_bytes)
    h.update(b"\0model:" + model.encode())
    for prompt_id in sorted(prompt_versions):
        h.update(f"\0prompt:{prompt_id}:{prompt_versions[prompt_id]}".encode())
    return h.hexdigest()


class PlanCache(Protocol):
    def get(self, key: str) -> Plan | None: ...
    def set(self, key: str, plan: Plan) -> None: ...


class FileSystemPlanCache:
    """Simple JSON-on-disk cache. Swappable for Redis/DB via the PlanCache protocol
    without touching PlanService."""

    def __init__(self, cache_dir: str | Path = ".cache/plans"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def get(self, key: str) -> Plan | None:
        path = self._path(key)
        if not path.exists():
            return None
        try:
            return Plan.model_validate_json(path.read_text())
        except (json.JSONDecodeError, ValueError):
            # Corrupt cache entry — treat as a miss rather than crashing the request.
            return None

    def set(self, key: str, plan: Plan) -> None:
        self._path(key).write_text(plan.model_dump_json(indent=2))


def get_default_cache() -> PlanCache:
    """Postgres when DATABASE_URL is set (e.g. running under docker-compose),
    local filesystem otherwise (plain `uvicorn app.main:app` on a laptop).
    Lazily imports the Postgres driver so it's never required for the
    filesystem-only local dev path."""
    if settings.database_url:
        from app.core.db_cache import PostgresPlanCache

        return PostgresPlanCache(settings.database_url)
    return FileSystemPlanCache(settings.plan_cache_dir)
