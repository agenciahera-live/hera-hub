"""Passo 5.3, etapa f (30/11/2026): mensagem provisória de parabéns pela conquista nova (rodízio dos 4 dias).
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
    dependencies = [("engage", "0032_conquistas_gestao")]
    operations = [migrations.RunPython(carregar, migrations.RunPython.noop)]
