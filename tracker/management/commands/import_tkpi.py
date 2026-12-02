import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
from django.core.management.base import BaseCommand
from tracker.models import FoodItem

class Command(BaseCommand):
    help = "Import data gizi TKPI ke FoodItem (source='tkpi')"

    def add_arguments(self, parser):
        parser.add_argument(
            "csv_path", nargs="?",
            default=str(Path(__file__).resolve().parent.parent.parent / "data" / "tkpi_2017_simple.csv"),
        )

    def handle(self, *args, **options):
        created, updated, skipped = 0, 0, 0
        path = options["csv_path"]

        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                kode = row["kode"].strip()
                if not kode:
                    skipped += 1
                    continue

                calories = self.to_decimal(row["energi_kkal"])
                protein = self.to_decimal(row["protein_g"])
                fat = self.to_decimal(row["lemak_g"])
                carbs = self.to_decimal(row["karbohidrat_g"])

                if calories is None:
                    skipped += 1
                    continue

                obj, is_created = FoodItem.objects.update_or_create(
                    external_id=f"TKPI-{kode}",
                    defaults={
                        "name": row["nama_bahan"].strip(),
                        "source": "tkpi",
                        "is_verified": True,
                        "serving_size_grams": Decimal("100"),
                        "calories": calories,
                        "protein": protein or Decimal("0"),
                        "fat": fat or Decimal("0"),
                        "carbs": carbs or Decimal("0"),
                    },
                )
                created += is_created
                updated += not is_created

        self.stdout.write(self.style.SUCCESS(
            f"Selesai. Baru: {created}, diperbarui: {updated}, dilewati: {skipped}"
        ))

    @staticmethod
    def to_decimal(value):
        value = (value or "").strip()
        if value in ("", "-"):
            return None
        try:
            return Decimal(value)
        except InvalidOperation:
            return None