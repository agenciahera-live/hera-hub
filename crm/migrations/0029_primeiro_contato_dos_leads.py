# Especificação dos leads, versão 4 (21/12/2026): status "Primeiro contato enviado" e a data do primeiro contato.

from django.db import migrations, models


def forward(apps, schema_editor):
    """Atendimentos que já saíram de "Novo": o primeiro contato é a primeira mudança de status feita pela recrutadora
    (evento de status com autora, saindo de "novo"). A rotina e a base de criadores não têm autora e não contam."""
    schema_editor.execute("SELECT set_config('app.system', 'on', false)")
    Attendance = apps.get_model("crm", "LeadAttendance")
    Event = apps.get_model("crm", "LeadEvent")
    for att in Attendance.objects.filter(first_contact_at__isnull=True):
        ev = (Event.objects.filter(attendance=att, kind="status", old="novo", author__isnull=False)
              .order_by("at", "pk").first())
        if ev:
            att.first_contact_at = ev.at
            att.save(update_fields=["first_contact_at"])
    schema_editor.execute("SELECT set_config('app.system', 'off', false)")


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0028_convites_de_agencia'),
    ]

    operations = [
        migrations.AddField(
            model_name='leadattendance',
            name='first_contact_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='primeiro contato em'),
        ),
        migrations.AlterField(
            model_name='leadattendance',
            name='status',
            field=models.CharField(choices=[('novo', 'Novo'), ('primeiro_contato', 'Primeiro contato enviado'), ('em_conversa', 'Em conversa no WhatsApp'), ('sem_resposta', 'Não respondeu no WhatsApp'), ('live_teste_agendada', 'Live teste agendada'), ('fez_live_teste', 'Fez live teste'), ('agenciado', 'Aprovado(a) / agenciado(a)'), ('sem_interesse', 'Sem interesse'), ('nao_elegivel', 'Não elegível (menor, outra agência…)')], default='novo', max_length=20),
        ),
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
