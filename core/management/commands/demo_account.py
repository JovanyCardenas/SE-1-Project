from django.core.management.base import BaseCommand, CommandError

from core.demo import DemoAccountError, create_demo_account, delete_demo_account


class Command(BaseCommand):
    help = "Create or delete the local demo student account and its sample assignments."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("create", "delete"))

    def handle(self, *args, **options):
        if options["action"] == "delete":
            if not delete_demo_account():
                raise CommandError("No managed demo account exists.")
            self.stdout.write("Demo account deleted.")
            return

        try:
            created = create_demo_account()
        except DemoAccountError as error:
            raise CommandError(str(error)) from error
        self.stdout.write("Demo account created." if created else "Demo account already exists.")
