"""Shared authorization and consent checks. Never echo submitted data in errors."""
import hashlib
import hmac
import secrets
import unicodedata


class Rejection(Exception):
    def __init__(self, status, code, detail):
        self.status, self.code, self.detail = status, code, detail


def locked():
    raise Rejection(403, "PRIVATE_CAPSULE_LOCKED", "该时间胶囊仅本人可见，口令或专属访问令牌无效")


def check_creation(confirmed, visibility):
    if visibility != "private":
        raise Rejection(400, "PUBLIC_REQUIRES_EXPLICIT_CONSENT", "请先私密封存，再由本人二次显式授权公开")
    if confirmed is not True:
        raise Rejection(400, "CONFIRMATION_REQUIRED", "请先本人确认内容")


def check_consent(ack, statement):
    if ack is not True or not isinstance(statement, str) or not any(
        unicodedata.category(char)[0] in "LN" for char in statement
    ):
        raise Rejection(400, "EXPLICIT_CONSENT_REQUIRED", "请勾选本人同意并填写公开声明")


def pass_hash(passcode, salt):
    return hashlib.pbkdf2_hmac("sha256", passcode.encode(), bytes.fromhex(salt), 600_000).hex()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def is_public(row):
    return row["visibility"] == "public" and row["public_consent"] == 1


def authorize(conn, row, request, *, owner_only=False, query=False, body=None, issue=False):
    """Return the owner's capability, or None for an anonymous public reader."""
    headers = request.headers
    token = headers.get("x-capsule-token")
    passcode = headers.get("x-capsule-passcode")
    if not token and not passcode:
        if query:
            token = request.query_params.get("token")
        if body:
            token, passcode = body.access_token, body.passcode
    if not row["is_demo"]:
        cid = row["capsule_id"]
        if token and len(token) <= 128:
            digest = token_hash(token)
            if hmac.compare_digest(row["token_hash"], digest) or conn.execute(
                "SELECT 1 FROM owner_tokens WHERE capsule_id=? AND token_hash=?", (cid, digest)
            ).fetchone():
                return token
        if passcode and len(passcode) <= 32 and hmac.compare_digest(
            row["passcode_hash"], pass_hash(passcode, row["passcode_salt"])
        ):
            if not issue:
                return True
            # Never store the original bearer or invalidate a previously issued private link.
            fresh = secrets.token_urlsafe(32)
            conn.execute("INSERT INTO owner_tokens VALUES (?,?)", (cid, token_hash(fresh)))
            return fresh
    if owner_only or not is_public(row):
        locked()
    return None
