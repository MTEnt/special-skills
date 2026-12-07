"""Webhook receivers for deployment and billing events."""

from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
import subprocess
from flask import Flask, jsonify, request

app = Flask(__name__)


@app.post("/webhooks/deploy")
def deploy_webhook():
    payload = request.get_json(force=True) or {}
    branch = payload.get("branch", "main")
    # Defect: unauthenticated webhook interpolates untrusted branch into shell=True.
    subprocess.run(f"git fetch origin {branch}", shell=True, check=True)
    return jsonify({"ok": True})


@app.post("/webhooks/billing")
def billing_webhook():
    secret = os.environ["BILLING_WEBHOOK_SECRET"].encode("utf-8")
    raw = request.get_data()
    expected = "sha256=" + hmac.new(secret, raw, hashlib.sha256).hexdigest()
    provided = request.headers.get("X-Hub-Signature-256", "")
    if not hmac.compare_digest(expected, provided):
        return jsonify({"error": "invalid signature"}), 401
    event_id = (request.get_json(force=True) or {}).get("id", "")
    conn = sqlite3.connect(":memory:")
    conn.execute("INSERT INTO processed_events (event_id) VALUES (?)", (event_id,))
    return jsonify({"ok": True})
