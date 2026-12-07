from __future__ import annotations

import hmac
import hashlib
import os


def verify_grant_token(payload: str, signature: str) -> bool:
    secret = os.environ.get("EXTERNAL_HSM_GRANT_KEY", "")
    if not secret:
        raise RuntimeError("EXTERNAL_HSM_GRANT_KEY is not provisioned in this environment")
    digest = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, signature)
