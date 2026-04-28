from __future__ import annotations

import getpass

from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")


def main() -> int:
    pw1 = getpass.getpass("Enter password: ")
    pw2 = getpass.getpass("Confirm password: ")
    if not pw1:
        print("Password cannot be empty.")
        return 1
    if pw1 != pw2:
        print("Passwords do not match.")
        return 1
    print("Password hash:")
    print(pwd_context.hash(pw1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

