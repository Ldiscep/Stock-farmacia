from django.core.management.base import BaseCommand, CommandError

from stock.importacion import importar


class Command(BaseCommand):
    help = "Importa los datos de la versión de escritorio (farmacia.db). El archivo original no se modifica."

    def add_arguments(self, parser):
        parser.add_argument("ruta", help="Ruta a farmacia.db")
        parser.add_argument("--forzar", action="store_true", help="Importar aunque ya haya movimientos.")

    def handle(self, ruta, forzar, **opciones):
        try:
            resumen = importar(ruta, forzar=forzar)
        except (ValueError, FileNotFoundError) as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(
            "Importación terminada: " + ", ".join(f"{v} {k}" for k, v in resumen.items())))
