from __future__ import annotations


def list_projects(records: list[dict]) -> list[str]:
    return [item["name"] for item in records]
