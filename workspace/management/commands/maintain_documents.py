from django.core.management.base import BaseCommand

from services.settings import load
from workspace.retention import expired


class Command(BaseCommand):
    help = "Applique la durée de conservation des documents convertis."

    def handle(self, *args, **options):
        eligible = expired(load())
        while keys := list(eligible.values_list("pk", flat=True)[:100]):
            eligible.filter(pk__in=keys).delete()
