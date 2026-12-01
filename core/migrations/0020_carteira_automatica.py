# Carteira automática (decisão da Mariana de 01/12/2026): gestora padrão dos criadores novos e grupos parceiros fora.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

# Decisão 3B: só Lunow e Impulse ficam fora; grupos novos entram, até alguém marcar a caixinha.
OUTSIDE = ("lunow", "impulse")


def mark_partners(apps, schema_editor):
    PartnerGroup = apps.get_model("core", "PartnerGroup")
    for pg in PartnerGroup.objects.filter(is_direct=False):
        if any(word in pg.name.lower() for word in OUTSIDE):
            pg.outside_auto_portfolio = True
            pg.save(update_fields=["outside_auto_portfolio"])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0019_idiomas_academy'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='agencysettings',
            name='default_manager',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+',
                to=settings.AUTH_USER_MODEL, verbose_name='gestora padrão dos criadores novos',
                help_text='Todo criador novo que a leitura do Backstage trouxer entra direto na carteira desta gestora, menos os '
                          'dos grupos parceiros marcados com "fica fora da carteira automática". Ela também pode passar um '
                          'criador da carteira dela para outra gestora, na ficha. Vazio = ninguém entra sozinho em carteira.'),
        ),
        migrations.AddField(
            model_name='partnergroup',
            name='outside_auto_portfolio',
            field=models.BooleanField(
                default=False, verbose_name='fica fora da carteira automática',
                help_text='Marcado, os criadores novos deste grupo não entram sozinhos na carteira da gestora padrão '
                          '(Configurações da agência). Decisão de 01/12/2026: Lunow e Impulse ficam fora.'),
        ),
        migrations.RunPython(mark_partners, migrations.RunPython.noop),
    ]
