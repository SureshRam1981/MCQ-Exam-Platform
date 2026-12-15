"""Admin commands: python -m app.cli create-admin EMAIL [--name NAME]  (password via prompt/env)"""
import argparse
import getpass
import os

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services import auth


def main() -> None:
    parser = argparse.ArgumentParser(prog="gmep")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("create-admin", "create-user"):
        p = sub.add_parser(name)
        p.add_argument("email")
        p.add_argument("--name", default="")
    args = parser.parse_args()
    password = os.environ.get("GMEP_NEW_USER_PASSWORD") or getpass.getpass("Password: ")
    role = "ADMIN" if args.cmd == "create-admin" else "CANDIDATE"
    with SessionLocal() as db:
        user = auth.create_user(db, get_settings(), args.email, password, args.name, role)
    print(f"Created {role.lower()} {user.email}")


if __name__ == "__main__":
    main()
