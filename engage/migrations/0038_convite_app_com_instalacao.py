"""Mensagem CONVITE-APP (acesso ao app) com o passo a passo para instalar o app como ícone no celular
(pedido da Mariana de 16/12/2026), para o criador não precisar entrar sempre pelo Safari.

Só troca se o texto ainda for o padrão de 18/11; texto editado pela agência na tela Mensagens fica como está.
O texto anterior fica guardado como versão.
"""
from django.db import migrations

ANTES = ("Oi {nome}! 💜 A Hera tem um app só seu, pra você acompanhar suas LIVEs, seu progresso e as campanhas.\n\n"
         "Pra entrar pela primeira vez:\n1. Abra {link_app}\n2. Informe o seu @ do TikTok e este código: {codigo_acesso}\n"
         "3. Cadastre o seu e-mail e crie uma senha\n\nO código vale até {codigo_validade}. "
         "Depois é só entrar com o e-mail e a senha. Qualquer dúvida, me chama aqui!")


def atualizar(apps, schema_editor):
    from engage import playbook

    novo = next(m["body"] for m in playbook.MESSAGES if m["code"] == "CONVITE-APP")
    MessageTemplate = apps.get_model("engage", "MessageTemplate")
    MessageVersion = apps.get_model("engage", "MessageVersion")
    schema_editor.execute("SELECT set_config('app.system', 'on', false)")
    for t in MessageTemplate.objects.filter(code="CONVITE-APP", body=ANTES):
        MessageVersion.objects.create(template_id=t.pk, title=t.title, body=t.body)
        MessageTemplate.objects.filter(pk=t.pk).update(body=novo)
    schema_editor.execute("SELECT set_config('app.system', 'off', false)")


class Migration(migrations.Migration):
    dependencies = [("engage", "0037_mensagem_um_a_um_marcado")]
    operations = [migrations.RunPython(atualizar, migrations.RunPython.noop)]
