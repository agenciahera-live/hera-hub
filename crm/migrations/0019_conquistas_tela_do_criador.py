"""Passo 5.3, etapa d (tela Conquistas e prêmios do criador).

- crm_award.approved_on: o dia em que as sócias aprovaram. Preenchido aqui para os prêmios já aprovados.
- crm_creatorprivate.godparent: Padrinho ou Madrinha na carta de Indicações (o criador escolhe no Perfil)."""
from django.db import migrations, models


def preencher_aprovados(apps, schema_editor):
    Award = apps.get_model("crm", "Award")
    for aw in Award.objects.filter(approval__decision="aprovar", approval__decided_at__isnull=False).select_related("approval"):
        aw.approved_on = aw.approval.decided_at.date()
        aw.save(update_fields=["approved_on"])


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0018_mensagem_enviada_editada"),
    ]

    operations = [
        migrations.AddField(
            model_name="award",
            name="approved_on",
            field=models.DateField(blank=True, null=True, verbose_name="aprovado pelas sócias em"),
        ),
        migrations.AddField(
            model_name="creatorprivate",
            name="godparent",
            field=models.CharField(blank=True, choices=[("padrinho", "Padrinho"), ("madrinha", "Madrinha")], max_length=10,
                                   verbose_name="carta de Indicações: Padrinho ou Madrinha"),
        ),
        migrations.RunPython(preencher_aprovados, migrations.RunPython.noop),
    ]
