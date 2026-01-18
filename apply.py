#!/usr/bin/env python3
import hashlib
import hmac
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

SUBMISSION_URL = "https://b12.io/apply/submission"

def iso8601_utc_now() -> str:
    now = datetime.now(timezone.utc)
    ms = int(now.microsecond / 1000)
    return now.strftime(f"%Y-%m-%dT%H:%M:%S.{ms:03d}Z")

def build_payload() -> dict:
    required_env = [
        "APPLICANT_NAME",
        "APPLICANT_EMAIL",
        "RESUME_LINK",
        "REPOSITORY_LINK",
        "ACTION_RUN_LINK",
    ]
    missing = [k for k in required_env if not os.getenv(k)]
    if missing:
        raise RuntimeError(f"Missing required env vars: {', '.join(missing)}")

    return {
        "timestamp": iso8601_utc_now(),
        "name": os.environ["APPLICANT_NAME"],
        "email": os.environ["APPLICANT_EMAIL"],
        "resume_link": os.environ["RESUME_LINK"],
        "repository_link": os.environ["REPOSITORY_LINK"],
        "action_run_link": os.environ["ACTION_RUN_LINK"],
    }

def canonical_json_bytes(payload: dict) -> bytes:
    body_str = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return body_str.encode("utf-8")

def signature_header(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"

def post_submission(body: bytes, sig_header_value: str) -> dict:
    req = urllib.request.Request(
        SUBMISSION_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "X-Signature-256": sig_header_value,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp_body = resp.read().decode("utf-8", errors="replace")
            if resp.status != 200:
                raise RuntimeError(f"HTTP {resp.status}: {resp_body}")
            return json.loads(resp_body)
    except Exception as e:
        raise RuntimeError(f"Submission failed: {e}") from e

def main() -> int:
    signing_secret = os.getenv("SIGNING_SECRET")
    if not signing_secret:
        raise RuntimeError("Missing SIGNING_SECRET env var (store it as a GitHub Actions secret).")

    payload = build_payload()
    body = canonical_json_bytes(payload)
    sig = signature_header(body, signing_secret)

    result = post_submission(body, sig)

    if not result.get("success") or "receipt" not in result:
        raise RuntimeError(f"Unexpected response: {result}")

    print(result["receipt"])
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
