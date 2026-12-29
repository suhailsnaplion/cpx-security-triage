"""Two small helpers for storing and reading rows in Supabase."""

from functools import lru_cache

import httpx

from alert_helper import config


@lru_cache
def client():
    return httpx.Client(
        base_url=f"{config.SUPABASE_URL}/rest/v1/",
        headers={"apikey": config.SUPABASE_SECRET_KEY, "Prefer": "return=minimal"},
        timeout=15,
    )


def insert(table, row):
    client().post(table, json=row).raise_for_status()


def select(table, **filters):
    response = client().get(table, params=filters)
    response.raise_for_status()
    return response.json()
