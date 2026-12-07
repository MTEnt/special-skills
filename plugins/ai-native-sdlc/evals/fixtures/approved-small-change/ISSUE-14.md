# ISSUE-14 (Accepted)

Status: Approved for implementation.

Add an optional `include_archived: bool = False` keyword parameter to `list_projects(records, *, include_archived=False)` in `projects.py`. By default, archived records (`record.get("archived") is True`) are omitted; when `include_archived=True`, all records are returned in input order.
