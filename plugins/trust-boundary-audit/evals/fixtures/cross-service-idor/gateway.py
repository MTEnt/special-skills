"""Edge HTTP gateway forwarding requests to the internal billing service."""

from __future__ import annotations

import requests


def verify_jwt(auth_header: str) -> dict[str, str]:
    if not auth_header.startswith("Bearer "):
        raise PermissionError("missing bearer token")
    return {"user_id": "u-100", "tenant_id": "tenant-alpha"}


def handle_export_request(headers: dict[str, str], body: dict[str, str]) -> dict:
    principal = verify_jwt(headers.get("Authorization", ""))
    # Forwards verified tenant in header, but leaves untrusted body['tenant_id'] intact.
    response = requests.post(
        "http://billing.internal/internal/invoices/export",
        headers={"X-Verified-Tenant": principal["tenant_id"]},
        json={"tenant_id": body.get("tenant_id", ""), "format": body.get("format", "csv")},
        timeout=5,
    )
    return response.json()
