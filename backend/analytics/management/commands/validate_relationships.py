from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from analytics.relationship_validation import validate_existing_relationships

User = get_user_model()


class Command(BaseCommand):
    help = (
        "Auto-confirm exact column-name matches and validate remaining Suggested "
        "relationships for an account using imported data."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--account-id",
            type=int,
            help="User/account id to validate.",
        )
        parser.add_argument(
            "--username",
            type=str,
            help="Username of the account to validate.",
        )
        parser.add_argument(
            "--all",
            action="store_true",
            help="Validate Suggested relationships for all accounts.",
        )
        parser.add_argument(
            "--include-all-statuses",
            action="store_true",
            help="Also refresh evidence for non-suggested rows (still preserves manual).",
        )

    def handle(self, *args, **options):
        account_id = options.get("account_id")
        username = options.get("username")
        run_all = options.get("all")
        only_suggested = not options.get("include_all_statuses")

        accounts: list[int] = []
        if run_all:
            accounts = list(User.objects.values_list("id", flat=True))
        elif account_id:
            accounts = [account_id]
        elif username:
            user = User.objects.filter(username=username).first()
            if not user:
                raise CommandError(f"User '{username}' not found.")
            accounts = [user.id]
        else:
            raise CommandError("Provide --account-id, --username, or --all.")

        for uid in accounts:
            summary = validate_existing_relationships(
                uid,
                only_suggested=only_suggested,
                force=False,
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"account={uid} processed={summary['processed']} "
                    f"auto_confirmed={summary['auto_confirmed']} "
                    f"kept_suggested={summary['kept_suggested']} "
                    f"auto_rejected={summary['auto_rejected']} "
                    f"skipped_manual={summary['skipped_manual']}"
                )
            )
