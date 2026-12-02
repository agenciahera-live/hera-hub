"""1:1 marcado pelo app (02/12/2026, item 9): mensagem provisória 1A1-MARCADO, com o link do Meet entre colchetes.
Só cria o que falta; não mexe em nenhuma mensagem existente. O texto espera a revisão da Mariana."""
from django.db import migrations


def carregar(apps, schema_editor):
    from engage.library import sync_defaults

    Agency = apps.get_model("core", "Agency")
    MessageTemplate = apps.get_model("engage", "MessageTemplate")
    MessageVersion = apps.get_model("engage", "MessageVersion")
    for ag in Agency.objects.all():
        sync_defaults(ag, MessageTemplate=MessageTemplate, MessageVersion=MessageVersion)


class Migration(migrations.Migration):
    dependencies = [("engage", "0036_lembrete_campanha_nova")]
    operations = [migrations.RunPython(carregar, migrations.RunPython.noop)]
