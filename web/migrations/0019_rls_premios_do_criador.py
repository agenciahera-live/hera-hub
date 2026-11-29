"""Segurança no banco: o criador vê os próprios prêmios aprovados (passo 5.3, etapa d; decisão 2A de 23/11/2026).

Na tela Conquistas e prêmios aparece o que ele ganhou, com o valor do Pix quando houver, e a situação da entrega.
Prêmio que ainda espera as sócias, ou que não foi aprovado, não aparece (approved_on vazio). Só leitura: o criador
continua sem gravar, mudar ou apagar prêmio. As outras regras de crm_award seguem as de web/migrations/0016.
"""
from django.db import migrations

T = "crm_award"

FORWARD = f"""
CREATE POLICY {T}_select_own ON {T} FOR SELECT USING (hera_is_own(creator_id) AND approved_on IS NOT NULL);
"""

REVERSE = f"DROP POLICY IF EXISTS {T}_select_own ON {T};\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0018_rls_conquistas"), ("crm", "0019_conquistas_tela_do_criador")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
