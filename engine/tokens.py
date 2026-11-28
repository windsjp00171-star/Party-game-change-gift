"""房號與 token。token 只存雜湊值，原文只在發給裝置的那一次出現。"""
import hashlib
import re
import secrets

# 6 碼，不含容易看錯的 0/O/1/I
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
CODE_RE = re.compile(rf"^[{CODE_ALPHABET}]{{{CODE_LENGTH}}}$")


def new_room_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(code: str) -> str | None:
    """把使用者輸入的房號轉大寫並驗證；不合法回 None。"""
    code = (code or "").strip().upper()
    return code if CODE_RE.match(code) else None


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # token 本身有 256 bit 隨機性，用 sha256 即可，不需要慢雜湊
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
