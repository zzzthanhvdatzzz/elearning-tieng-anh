"""Create an administrator on an initialized database without loading demo accounts."""

import argparse
import os
from getpass import getpass

from app.db import SessionLocal
from app.services.admin import create_user


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Quản trị")
    args = parser.parse_args()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD")
    if password is None:
        password = getpass("Mật khẩu quản trị: ")
        if password != getpass("Nhập lại mật khẩu: "):
            raise SystemExit("Hai mật khẩu phải giống nhau.")
    if len(password) < 12 or len(password.encode("utf-8")) > 72:
        raise SystemExit("Mật khẩu phải có ít nhất 12 ký tự và dài tối đa 72 byte.")
    with SessionLocal() as db:
        _, error = create_user(db, args.email, args.name, "admin", password)
    if error:
        raise SystemExit(error)
    print("Đã tạo tài khoản quản trị.")


if __name__ == "__main__":
    main()
