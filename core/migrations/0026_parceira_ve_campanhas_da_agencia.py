"""Opção por grupo parceiro: a gestora parceira vê as Campanhas da Agência (pedido da Mariana de 22/12/2026).
Começa desmarcada: nada muda até uma sócia marcar em Configurações → Grupos parceiros."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0025_referencias_da_performance")]
    operations = [
        migrations.AddField(
            model_name="partnergroup",
            name="partner_sees_agency_campaigns",
            field=models.BooleanField(
                default=False, verbose_name="a gestora parceira vê as Campanhas da Agência",
                help_text="Marcado, a gestora parceira deste grupo vê na tela Campanhas as Campanhas da Agência (as internas da "
                          "Hera, lidas do Backstage), só para ler, como as do TikTok. Pedido da Mariana de 22/12/2026."),
        ),
    ]
