"""Segurança no banco para o fechamento das recrutadoras (etapa 3, 21/12/2026; regras em crm/closing.py).

Contrato das recrutadoras, regra das comissões, impostos do RPA e ajustes das sócias: lê e grava só a sócia (papel
admin) e o sistema. A recrutadora vê os próprios demonstrativos por `crm.closing.my_statements`, que roda como sistema
dentro do serviço e filtra pela recrutadora logada.
"""
from django.db import migrations

TABLES = ["crm_recruitercontract", "crm_commissionrule", "crm_taxyear", "crm_closingadjustment"]
COND = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']))"

FORWARD = "\n".join(
    f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;\n"
    f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY;\n"
    f"CREATE POLICY {t}_socias ON {t} FOR ALL USING {COND} WITH CHECK {COND};"
    for t in TABLES)
REVERSE = "\n".join(f"DROP POLICY IF EXISTS {t}_socias ON {t};\nALTER TABLE {t} DISABLE ROW LEVEL SECURITY;" for t in TABLES)


class Migration(migrations.Migration):
    dependencies = [("web", "0030_rls_recrutamento"), ("crm", "0033_carga_regra_e_impostos")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
