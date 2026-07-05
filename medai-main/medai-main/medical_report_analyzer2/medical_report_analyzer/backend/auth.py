"""
auth.py
Secure user authentication using hashlib (PBKDF2-HMAC-SHA256) with a
per-user random salt, backed by a simple JSON file "database".

No plaintext passwords are ever stored or logged.
"""

import json
import os
import hashlib
import binascii
import re
import threading

# Path to the mock JSON user database (relative -> deployable on Streamlit Cloud)
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
USERS_FILE = os.path.join(DATA_DIR, "users.json")

_lock = threading.Lock()

PBKDF2_ITERATIONS = 260_000
SALT_BYTES = 16

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _ensure_store():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)


def _load_users() -> dict:
    _ensure_store()
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def _save_users(users: dict) -> None:
    _ensure_store()
    tmp_file = USERS_FILE + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)
    os.replace(tmp_file, USERS_FILE)


def _hash_password(password: str, salt: bytes = None) -> str:
    """Return 'salt$hash' hex string using PBKDF2-HMAC-SHA256."""
    if salt is None:
        salt = os.urandom(SALT_BYTES)
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return f"{binascii.hexlify(salt).decode()}${binascii.hexlify(dk).decode()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, _ = stored.split("$")
        salt = binascii.unhexlify(salt_hex)
    except (ValueError, binascii.Error):
        return False
    candidate = _hash_password(password, salt)
    # constant-time compare
    return hashlib.sha256(candidate.encode()).digest() == hashlib.sha256(stored.encode()).digest()


def validate_password_strength(password: str) -> tuple[bool, str]:
    if len(password) < 6:
        return False, "Password must be at least 6 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        return False, "Password must contain at least one letter and one number."
    return True, ""


def register_user(username: str, email: str, password: str) -> tuple[bool, str]:
    username = username.strip()
    email = email.strip().lower()

    if not username:
        return False, "Username cannot be empty."
    if not EMAIL_REGEX.match(email):
        return False, "Please enter a valid email address."

    ok, msg = validate_password_strength(password)
    if not ok:
        return False, msg

    with _lock:
        users = _load_users()
        if username in users:
            return False, "Username already exists. Please choose another."
        for u in users.values():
            if u.get("email") == email:
                return False, "An account with this email already exists."

        users[username] = {
            "email": email,
            "password_hash": _hash_password(password),
        }
        _save_users(users)

    return True, "Account created successfully. You can now log in."


def verify_user(username: str, password: str) -> tuple[bool, str]:
    username = username.strip()
    with _lock:
        users = _load_users()

    if username not in users:
        return False, "Invalid username or password."

    stored_hash = users[username]["password_hash"]
    if _verify_password(password, stored_hash):
        return True, "Login successful."
    return False, "Invalid username or password."


def user_exists(username: str) -> bool:
    users = _load_users()
    return username.strip() in users
