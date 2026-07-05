"""
test_auth.py
Validates registration, login, password hashing/verification, and
duplicate-user handling. Uses an isolated temp JSON file so it never
touches the real data/users.json.
"""

import os
import sys
import tempfile
import importlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _fresh_auth_module(tmp_dir):
    """Reload backend.auth pointed at an isolated temp users file."""
    import backend.auth as auth
    importlib.reload(auth)
    auth.DATA_DIR = tmp_dir
    auth.USERS_FILE = os.path.join(tmp_dir, "users.json")
    return auth


def test_auth():
    with tempfile.TemporaryDirectory() as tmp_dir:
        auth = _fresh_auth_module(tmp_dir)

        # 1. Register a new user successfully
        ok, msg = auth.register_user("alice", "alice@example.com", "Passw0rd")
        assert ok, f"Expected successful registration, got: {msg}"

        # 2. Duplicate username should fail
        ok, msg = auth.register_user("alice", "other@example.com", "Passw0rd")
        assert not ok, "Duplicate username should not be allowed to register"

        # 3. Duplicate email (different username) should fail
        ok, msg = auth.register_user("alice2", "alice@example.com", "Passw0rd")
        assert not ok, "Duplicate email should not be allowed to register"

        # 4. Weak password should be rejected
        ok, msg = auth.register_user("bob", "bob@example.com", "abc")
        assert not ok, "Weak password should be rejected"

        # 5. Invalid email should be rejected
        ok, msg = auth.register_user("carol", "not-an-email", "Passw0rd")
        assert not ok, "Invalid email should be rejected"

        # 6. Correct login succeeds
        ok, msg = auth.verify_user("alice", "Passw0rd")
        assert ok, f"Expected login success, got: {msg}"

        # 7. Wrong password fails
        ok, msg = auth.verify_user("alice", "WrongPassword1")
        assert not ok, "Wrong password should not authenticate"

        # 8. Unknown username fails
        ok, msg = auth.verify_user("nonexistent_user", "whatever1")
        assert not ok, "Unknown username should not authenticate"

        # 9. Passwords are never stored in plaintext
        users = auth._load_users()
        stored_hash = users["alice"]["password_hash"]
        assert "Passw0rd" not in stored_hash, "Password must not be stored in plaintext!"
        assert "$" in stored_hash, "Stored hash should contain a salt$hash separator"

        # 10. user_exists helper
        assert auth.user_exists("alice") is True
        assert auth.user_exists("ghost") is False

    print("test_auth: ALL CHECKS PASSED")


if __name__ == "__main__":
    test_auth()
