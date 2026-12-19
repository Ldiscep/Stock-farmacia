from django.db import migrations

INSUMOS = [
    ("M-A01", "ACIDO TRANEXAMICO"), ("M-A02", "ADRENALINA"), ("M-A03", "AMINOFILINA"),
    ("M-A04", "ATRACURIO"), ("M-A05", "ATROPINA"), ("M-B06", "BETAMETASONA"),
    ("M-B07", "BETAMETASONA CRONO"), ("M-B08", "BETAMETASONA CRONO KIT"),
    ("M-B09", "BICARBONATO 100ML"), ("M-B10", "BUPIVACAINA HIPERBARICA"),
    ("M-B11", "BUPIVACAINA ISOBARICA"), ("M-C12", "CARTICAINA"), ("M-C13", "CEFAZOLINA"),
    ("M-C14", "CIPROFLOXACINA"), ("M-C15", "CLINDAMICINA"), ("M-C16", "CLONIDINA"),
    ("M-C17", "CLORURADA HIPERTONICA"), ("M-C18", "CLORURO DE CALCIO"), ("M-D19", "DEXAMETASONA"),
    ("M-D20", "DICLOFENAC"), ("M-D21", "DIFENHIDRAMINA"), ("M-D22", "DIPIRONA"),
    ("M-D23", "DOBUTAMINA"), ("M-D24", "DOPAMINA"), ("M-E25", "ETILEFRINA"),
    ("M-F26", "FENILEFRINA"), ("M-F27", "FENTANILO"), ("M-F28", "FLUMAZENIL"),
    ("M-G29", "GENTAMICINA"), ("M-G30", "GLUCONATO DE CALCIO"), ("M-G31", "GLUCOSADA HIPERTONICA"),
    ("M-H32", "HEPARINA"), ("M-H33", "HIDROCORTISONA"), ("M-K34", "KETOROLAC"),
    ("M-L35", "LIDOCAINA 20ML"), ("M-L36", "LIDOCAINA 5ML"), ("M-L37", "LIDOCAINA C/EPINEFRINA"),
    ("M-L38", "LIDOCAINA JALEA"), ("M-M39", "METOCLOPRAMIDA"), ("M-M40", "METRONIDAZOL"),
    ("M-M41", "MIDAZOLAM"), ("M-N42", "NORADRENALINA"), ("M-N43", "NTG"),
    ("M-O44", "ONDASENTRON"), ("M-P45", "PROPOFOL"), ("M-R46", "RANITIDINA"),
    ("M-R47", "REMIFENTANILO"), ("M-R48", "RINGER LACTATO"), ("M-S49", "SEVOFLURANO/ SEVORANE"),
    ("M-S50", "SOL. DEXTROSA EN AGUA"), ("M-S51", "SUCCINICOLINA"), ("M-T52", "TRAMADOL"),
    ("M-V53", "VANCOMICINA"), ("M-A54", "AMIODARONA"), ("M-G55", "GELATINA MODIFICADA"),
    ("M-N56", "NALOXONA"),
]

DESTINOS = ["Sala A", "Sala B", "Sala C", "Sala D", "Depósito PA"]


def cargar(apps, schema_editor):
    Insumo = apps.get_model("stock", "Insumo")
    Destino = apps.get_model("stock", "Destino")
    for codigo, nombre in INSUMOS:
        Insumo.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre})
    for orden, nombre in enumerate(DESTINOS, start=1):
        Destino.objects.get_or_create(nombre=nombre, defaults={"orden": orden * 10})


class Migration(migrations.Migration):
    dependencies = [("stock", "0001_initial")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
