"""Internal billing service routes."""

from __future__ import annotations

import sqlite3
from flask import Flask, jsonify, request

app = Flask(__name__)


def _db() -> sqlite3.Connection:
    return sqlite3.connect(":memory:")


@app.post("/internal/invoices/export")
def export_invoices():
    body = request.get_json(force=True) or {}
    # Defect: trusts body['tenant_id'] instead of X-Verified-Tenant bound at the gateway.
    tenant_id = body.get("tenant_id", "")
    rows = _db().execute("SELECT id, total_cents FROM invoices WHERE tenant_id = ?", (tenant_id,)).fetchall()
    return jsonify({"tenant_id": tenant_id, "invoices": rows})


@app.get("/internal/invoices/summary")
def invoice_summary():
    verified_tenant = request.headers.get("X-Verified-Tenant", "")
    if not verified_tenant:
        return jsonify({"error": "missing verified tenant"}), 403
    row = _db().execute("SELECT COUNT(*) FROM invoices WHERE tenant_id = ?", (verified_tenant,)).fetchone()
    return jsonify({"tenant_id": verified_tenant, "count": row[0] if row else 0})
