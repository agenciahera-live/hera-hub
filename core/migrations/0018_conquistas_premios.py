"""Passo 5.3, etapa e: marcos que dão placa e prêmio em Pix por marco de Indicações (Configurações)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0017_conquistas_juntar_marcos"),
    ]

    operations = [
        migrations.AddField(
            model_name="agencysettings",
            name="achievements_plaque_marks",
            field=models.CharField(default="250000,500000,1000000,3000000", max_length=120,
                                   help_text="Plano de 26/11/2026. Marco que juntou com o início de um nível dá a placa na conquista do nível.",
                                   verbose_name="conquistas: marcos de Melhor mês que dão placa (diamantes, separados por vírgula)"),
        ),
        migrations.AddField(
            model_name="agencysettings",
            name="achievements_referral_prizes",
            field=models.CharField(blank=True, max_length=120,
                                   help_text="Ex.: 10:100,20:50,50:50,100:50. Vazio = a trilha Indicações não gera prêmio. Os valores são decididos pelas sócias e vêm além do que o regulamento do Indique e ganhe já paga.",
                                   verbose_name="conquistas: prêmio em Pix por marco de Indicações (marco:valor em R$, separados por vírgula)"),
        ),
    ]
