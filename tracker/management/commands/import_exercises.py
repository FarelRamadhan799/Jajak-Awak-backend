import csv
from pathlib import Path
from django.core.management.base import BaseCommand
from tracker.models import Exercise

class Command(BaseCommand):
    help = "Import data exercise dari exercises_github.csv ke model Exercise"

    def add_arguments(self, parser):
        parser.add_argument(
            "csv_path", nargs="?",
            default=str(Path(__file__).resolve().parent.parent.parent / "data" / "exercises_github.csv"),
        )

    def handle(self, *args, **options):
        created, updated, skipped = 0, 0, 0
        path = options["csv_path"]
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                external_id = row["external_id"].strip()
                name = row["name"].strip()
                category = row["category"].strip()
                video_id = row["video_id"].strip() or None

                if not external_id or not name:
                    skipped += 1
                    continue

                obj, is_created = Exercise.objects.update_or_create(
                    external_id=external_id,
                    defaults={
                        "name": name,
                        "category": category,
                        "video_id": video_id,
                    },
                )
                created += is_created 
                updated += is_created

        self.stdout.write(self.style.SUCCESS(
            f"Selesai. Baru: {created}, diperbarui: {updated}, dilewati: {skipped}"
        ))