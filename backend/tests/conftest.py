from __future__ import annotations

import os
from pathlib import Path


TEST_DATABASE = Path(__file__).resolve().parent / "test_face_verify.db"
if TEST_DATABASE.exists():
    TEST_DATABASE.unlink()
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DATABASE.as_posix()}"
os.environ.setdefault("FACE_BACKEND", "face_recognition")

TEST_ADMIN_PASSWORD = "made-up-test-password"
os.environ["ADMIN_EMAIL"] = "admin@faceverify.local"
# The hash of TEST_ADMIN_PASSWORD. Set before any app module reads the settings.
os.environ["ADMIN_PASSWORD_HASH"] = (
    "pbkdf2_sha256$310000$hicCRtTtgAeKZmJ5vO34qh-2$9Jw08emtIer2jQB_0esogvHJjs8GNCmIAS7MLsPf5_E"
)
