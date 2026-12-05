"""Private, copyable claim receipts carried in form bodies and signed sessions."""

from hashlib import sha256
import re
import secrets


CODE_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


def receipt_digest(code):
    if CODE_PATTERN.fullmatch(code):
        return sha256(code.encode("ascii")).hexdigest()
    return None


def new_receipt():
    code = secrets.token_urlsafe(32)
    return code, receipt_digest(code)
