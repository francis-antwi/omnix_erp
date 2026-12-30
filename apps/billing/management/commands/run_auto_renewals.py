"""Renew active auto-renew subscriptions whose period has ended."""

from django.core.management.base import BaseCommand

from apps.billing.services import run_auto_renewals


class Command(BaseCommand):
    help = "Renew active auto-renew subscriptions that reached their period end and create their next invoices."

    def add_arguments(self, parser):
        parser.add_argument("--no-email", action="store_true", help="Do not email the renewed companies.")

    def handle(self, *args, **options):
        invoices = run_auto_renewals(notify=not options["no_email"])
        self.stdout.write(self.style.SUCCESS(f"Auto renewed {len(invoices)} subscription period(s)."))
