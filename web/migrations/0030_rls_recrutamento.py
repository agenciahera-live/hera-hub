"""Segurança no banco para os dados de recrutamento do Backstage (etapa 2, 21/12/2026; regras em crm/recruitment.py).

Tabela de agentes, de quem é cada recruta, recrutas do mês, avaliados do mês, convites do Backstage, funil da Julia
e fechamentos das recrutadoras: lê e grava só a sócia (papel admin) e a rotina (sistema). Gestora, analista,
financeiro, conteúdo, gestora parceira, recrutadora e criadores não leem nada. O "Meu painel" da recrutadora (etapa 5)
vai mostrar só os números dela por um serviço próprio.
"""
from django.db import migrations

TABLES = ["crm_recruiteragent", "crm_recruitattribution", "crm_recruitmonth", "crm_creatorevaluation",
          "crm_backstageinvite", "crm_juliafunnelday", "crm_recruiterclosing", "crm_recruiterclosingline"]
COND = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']))"

FORWARD = "\n".join(
    f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;\n"
    f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY;\n"
    f"CREATE POLICY {t}_socias ON {t} FOR ALL USING {COND} WITH CHECK {COND};"
    for t in TABLES)
REVERSE = "\n".join(f"DROP POLICY IF EXISTS {t}_socias ON {t};\nALTER TABLE {t} DISABLE ROW LEVEL SECURITY;" for t in TABLES)


class Migration(migrations.Migration):
    dependencies = [("web", "0029_rls_convites"), ("crm", "0031_recrutamento_backstage")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
