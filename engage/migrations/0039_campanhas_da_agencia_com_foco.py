"""Campanhas da Agência (pedido da Mariana de 22/12/2026).

As campanhas lidas da aba "Campanhas dirigidas pela Agência" do Backstage passam a se chamar Campanha da Agência e
entram sempre com foco ligado. As que já chegaram pela leitura e não estão marcadas "não oferecer" ganham o foco agora.
"""
from django.db import migrations, models


def foco_nas_da_agencia(apps, schema_editor):
    Campaign = apps.get_model("engage", "Campaign")
    schema_editor.execute("SELECT set_config('app.system', 'on', false)")
    Campaign.objects.filter(backstage_tab="agencia", do_not_offer=False).update(featured=True)
    schema_editor.execute("SELECT set_config('app.system', 'off', false)")


class Migration(migrations.Migration):
    dependencies = [("engage", "0038_convite_app_com_instalacao")]
    operations = [
        migrations.AlterField(
            model_name="campaign",
            name="backstage_tab",
            field=models.CharField(blank=True, choices=[("plataforma", "Campanha da plataforma"), ("agencia", "Campanha da Agência")],
                                   max_length=12, verbose_name="aba do Backstage"),
        ),
        migrations.RunPython(foco_nas_da_agencia, migrations.RunPython.noop),
    ]
