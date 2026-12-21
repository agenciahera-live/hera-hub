"""Segurança no banco para as comissões já pagas antes do app (21/12/2026): só a sócia e o sistema."""
from django.db import migrations

T = "crm_paidbeforeapp"
COND = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']))"
FORWARD = (f"ALTER TABLE {T} ENABLE ROW LEVEL SECURITY;\nALTER TABLE {T} FORCE ROW LEVEL SECURITY;\n"
           f"CREATE POLICY {T}_socias ON {T} FOR ALL USING {COND} WITH CHECK {COND};")
REVERSE = f"DROP POLICY IF EXISTS {T}_socias ON {T};\nALTER TABLE {T} DISABLE ROW LEVEL SECURITY;"


class Migration(migrations.Migration):
    dependencies = [("web", "0031_rls_fechamento"), ("crm", "0034_ja_pagos_antes_do_app")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
