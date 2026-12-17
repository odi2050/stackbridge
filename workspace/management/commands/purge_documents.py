from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from workspace.models import Document

class Command(BaseCommand):
    help = "Supprime les documents convertis plus anciens que --days (historique préservé). Par défaut simulation."
    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90)
        parser.add_argument("--execute", action="store_true")
    def handle(self, *args, **opts):
        from django.core.management.base import CommandError
        if opts["days"] < 1:
            raise CommandError("--days doit être positif.")
        docs = Document.objects.filter(updated_at__lt=timezone.now()-timedelta(days=opts["days"]))
        count = docs.count()
        if opts["execute"]:
            docs.delete()
        self.stdout.write(f"{count} document(s) {'supprimé(s)' if opts['execute'] else 'éligible(s) (simulation)'}")
