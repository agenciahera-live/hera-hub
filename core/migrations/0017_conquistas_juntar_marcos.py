"""Decisão da Mariana de 29/11/2026 (B): marco igual ao início de um nível vira uma conquista só, a do nível.

Liga a chave nas agências que já existem (ninguém tinha mudado: as conquistas ainda não estrearam)."""
from django.db import migrations, models


def ligar(apps, schema_editor):
    apps.get_model("core", "AgencySettings").objects.update(achievements_merge_levels=True)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0016_conquistas"),
    ]

    operations = [
        migrations.AlterField(
            model_name="agencysettings",
            name="achievements_merge_levels",
            field=models.BooleanField(
                default=True,
                help_text="Ligado, um marco igual ao início de um nível (ex.: 250 mil e o Nível 5; 80 mil num mês e o Nível 3) "
                          "vira uma conquista só, a do nível. Decisão da Mariana de 29/11/2026: ligado.",
                verbose_name="conquistas: juntar marco de Melhor mês que coincide com o início de um nível"),
        ),
        migrations.RunPython(ligar, migrations.RunPython.noop),
    ]
