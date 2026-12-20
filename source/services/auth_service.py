import hashlib
import re
import secrets

from database.connection import connect


def digest(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 600000
    ).hex()


def authenticate(email: str, password: str, register: bool) -> int:
    email = email.strip().casefold()
    if (
        not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        or not 8 <= len(password) <= 256
    ):
        raise ValueError("Nhập email hợp lệ và mật khẩu từ 8 đến 256 ký tự.")
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if register:
            if user:
                raise ValueError("Email đã đăng ký.")
            salt = secrets.token_hex(16)
            return db.execute(
                "INSERT INTO users(email,password_hash) VALUES(?,?)",
                (email, salt + ":" + digest(password, salt)),
            ).lastrowid
        if user:
            salt, saved = user["password_hash"].split(":")
            if secrets.compare_digest(saved, digest(password, salt)):
                return user["id"]
        raise ValueError("Email hoặc mật khẩu không đúng.")
