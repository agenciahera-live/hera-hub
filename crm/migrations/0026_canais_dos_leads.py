"""Canais de origem padrão dos leads (16/12/2026) nas agências que já existem. Agência nova: core/bootstrap.py."""
from django.db import migrations

DEFAULT_CHANNELS = [
    ("conta_oficial", "Conta oficial da Hera", True, False, False, ""),
    ("julia", "Julia", True, False, False, ""),
    ("conta_recrutadora", "Conta de TikTok da recrutadora", False, True, False, ""),
    ("instagram", "Instagram", False, False, False, ""),
    ("indicacao", "Indicação", False, False, False, "Quem indicou"),
    ("outro", "Outro", False, False, True, "Qual canal"),
]


def forward(apps, schema_editor):
    Agency = apps.get_model("core", "Agency")
    LeadChannel = apps.get_model("crm", "LeadChannel")
    for ag in Agency.objects.all():
        for i, (code, name, routine, account, required, label) in enumerate(DEFAULT_CHANNELS):
            LeadChannel.objects.get_or_create(agency=ag, code=code, defaults={
                "name": name, "routine_only": routine, "asks_account": account, "detail_required": required,
                "detail_label": label, "order": i})


class Migration(migrations.Migration):
    dependencies = [("crm", "0025_leads_de_recrutamento"), ("core", "0023_leads_de_recrutamento")]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
