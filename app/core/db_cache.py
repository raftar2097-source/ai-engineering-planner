"""Postgres-backed PlanCache. Same protocol (get/set) as FileSystemPlanCache,
so PlanService never knows or cares which one it's talking to — this is a
drop-in swap when DATABASE_URL is set, wired up in caching.get_default_cache().

Schema is a single key-value table; no ORM/migration tool for one table.
"""
from __future__ import annotations

import json

import psycopg2
from psycopg2.extras import Json

from app.core.schemas import Plan

_SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    cache_key TEXT PRIMARY KEY,
    plan_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class PostgresPlanCache:
    def __init__(self, dsn: str):
        self._dsn = dsn
        self._ensure_schema()

    def _connect(self):
        return psycopg2.connect(self._dsn)

    def _ensure_schema(self) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(_SCHEMA)
            conn.commit()

    def get(self, key: str) -> Plan | None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT plan_json FROM plans WHERE cache_key = %s", (key,))
            row = cur.fetchone()
        if row is None:
            return None
        try:
            return Plan.model_validate(row[0])
        except ValueError:
            # Corrupt/stale row — treat as a miss rather than crashing the request.
            return None

    def set(self, key: str, plan: Plan) -> None:
        payload = Json(json.loads(plan.model_dump_json()))
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO plans (cache_key, plan_json) VALUES (%s, %s) "
                "ON CONFLICT (cache_key) DO UPDATE SET plan_json = EXCLUDED.plan_json",
                (key, payload),
            )
            conn.commit()
