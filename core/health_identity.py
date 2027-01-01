"""Loopback proof of the specific supervised worker, including Windows venv shims."""
import hashlib
import hmac
import re

TOKEN_ENV = "MTG_HEALTH_TOKEN"
CHALLENGE_HEADER = "X-MTG-Health-Challenge"
PROOF_HEADER = "X-MTG-Health-Proof"


def proof(token, challenge):
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        return None
    if not isinstance(challenge, str) or not re.fullmatch(r"[0-9a-f]{64}", challenge):
        return None
    return hmac.new(bytes.fromhex(token), bytes.fromhex(challenge), hashlib.sha256).hexdigest()


def matches(token, challenge, received):
    expected = proof(token, challenge)
    return bool(expected and isinstance(received, str) and re.fullmatch(r"[0-9a-f]{64}", received) and hmac.compare_digest(expected, received))
