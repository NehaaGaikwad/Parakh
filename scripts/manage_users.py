"""Bootstrap and role administration. Run on the server; never exposed over HTTP.

    python scripts/manage_users.py create --email a@example.com --role admin
    python scripts/manage_users.py set-role --email a@example.com --role reviewer

The password is read from a hidden prompt (or PARAKH_NEW_USER_PASSWORD for automation),
never from a command-line argument, so it cannot end up in shell history or `ps`.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from sqlalchemy import select  # noqa: E402

from parakh_api.auth import security, service  # noqa: E402
from parakh_api.persistence.database import session_factory_for  # noqa: E402
from parakh_api.persistence.models import USER_ROLES, UserModel  # noqa: E402


def run(argv: list[str], factory=None, password_reader=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="create a user")
    create.add_argument("--email", required=True)
    create.add_argument("--role", choices=USER_ROLES, default="user")
    setrole = sub.add_parser("set-role", help="change an existing user's role")
    setrole.add_argument("--email", required=True)
    setrole.add_argument("--role", choices=USER_ROLES, required=True)
    args = parser.parse_args(argv)

    if factory is None:
        url = os.environ.get("PARAKH_DATABASE_URL")
        if not url:
            print("PARAKH_DATABASE_URL is not set.", file=sys.stderr)
            return 2
        factory = session_factory_for(url)
    with factory() as session:
        if args.command == "create":
            password = (password_reader or _read_password)()
            try:
                user = service.register_user(session, email=args.email, password=password, role=args.role)
            except security.CredentialError as exc:
                print(f"Rejected: {exc}", file=sys.stderr)
                return 1
            except service.EmailAlreadyRegistered:
                print("A user with that email already exists.", file=sys.stderr)
                return 1
            service.record_audit(session, actor_id=None, event_type="cli.user_created", target_type="user", target_id=user.id, detail={"role": user.role})
            session.commit()
            print(f"Created {user.email} as {user.role}.")
            return 0
        user = session.scalar(select(UserModel).where(UserModel.email == security.normalize_email(args.email)))
        if user is None:
            print("No such user.", file=sys.stderr)
            return 1
        previous, user.role = user.role, args.role
        service.record_audit(session, actor_id=None, event_type="cli.role_changed", target_type="user", target_id=user.id, detail={"from": previous, "to": args.role})
        session.commit()
        print(f"{user.email}: {previous} -> {args.role}.")
        return 0


def _read_password() -> str:
    supplied = os.environ.get("PARAKH_NEW_USER_PASSWORD")
    if supplied:
        return supplied
    first, second = getpass.getpass("Password: "), getpass.getpass("Repeat password: ")
    if first != second:
        raise SystemExit("Passwords do not match.")
    return first


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
