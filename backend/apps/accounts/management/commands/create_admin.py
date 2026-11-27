"""Create an admin account. The only way admins are created: there's no signup.

The admin must enrol an authenticator at first login before anything works.
"""

from __future__ import annotations

import getpass
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.accounts.models import Role, User
from apps.audit.services import audit


class Command(BaseCommand):
    help = "Create a MindCare admin user (password is prompted, never passed as an argument)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--email", required=True)
        parser.add_argument("--phone", required=True)
        parser.add_argument("--full-name", required=True)

    def handle(self, *args: Any, **options: Any) -> None:
        if User.objects.get_by_identifier(options["email"]) or User.objects.get_by_identifier(
            options["phone"]
        ):
            raise CommandError("An account with that email or phone already exists.")
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            raise CommandError("Passwords don't match.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        user = User.objects.create_user(
            email=options["email"],
            phone=options["phone"],
            password=password,
            role=Role.ADMIN,
            full_name=options["full_name"],
        )
        audit("account.create_admin", target=user, metadata={"role": Role.ADMIN})
        self.stdout.write(
            self.style.SUCCESS(f"Admin created: {user.pk}. Enrol MFA at first login.")
        )
