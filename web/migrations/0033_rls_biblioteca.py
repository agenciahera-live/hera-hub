"""Segurança no banco para a biblioteca das recrutadoras (etapa 5, 21/12/2026; regras em crm/library.py).

- crm_librarymaterial: leem a sócia e as recrutadoras da agência; grava só a sócia (e o sistema).
- crm_materialread: cada recrutadora lê e grava só o próprio "já li"; a sócia lê tudo.
Gestora, analista, financeiro, conteúdo, gestora parceira e criadores não leem nada.
"""
from django.db import migrations

ADMIN = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']))"
TEAM = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin','recrutadora']))"
OWN = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']) OR (user_id = hera_uid() AND hera_has_role(agency_id, ARRAY['recrutadora'])))"

FORWARD = f"""
ALTER TABLE crm_librarymaterial ENABLE ROW LEVEL SECURITY;
ALTER TABLE crm_librarymaterial FORCE ROW LEVEL SECURITY;
CREATE POLICY crm_librarymaterial_select ON crm_librarymaterial FOR SELECT USING {TEAM};
CREATE POLICY crm_librarymaterial_insert ON crm_librarymaterial FOR INSERT WITH CHECK {ADMIN};
CREATE POLICY crm_librarymaterial_update ON crm_librarymaterial FOR UPDATE USING {ADMIN} WITH CHECK {ADMIN};
CREATE POLICY crm_librarymaterial_delete ON crm_librarymaterial FOR DELETE USING {ADMIN};
ALTER TABLE crm_materialread ENABLE ROW LEVEL SECURITY;
ALTER TABLE crm_materialread FORCE ROW LEVEL SECURITY;
CREATE POLICY crm_materialread_select ON crm_materialread FOR SELECT USING {OWN};
CREATE POLICY crm_materialread_insert ON crm_materialread FOR INSERT WITH CHECK {OWN};
CREATE POLICY crm_materialread_update ON crm_materialread FOR UPDATE USING {OWN} WITH CHECK {OWN};
CREATE POLICY crm_materialread_delete ON crm_materialread FOR DELETE USING {ADMIN};
"""
REVERSE = "\n".join(
    [f"DROP POLICY IF EXISTS crm_librarymaterial_{p} ON crm_librarymaterial;" for p in ("select", "insert", "update", "delete")]
    + [f"DROP POLICY IF EXISTS crm_materialread_{p} ON crm_materialread;" for p in ("select", "insert", "update", "delete")]
    + ["ALTER TABLE crm_librarymaterial DISABLE ROW LEVEL SECURITY;", "ALTER TABLE crm_materialread DISABLE ROW LEVEL SECURITY;"])


class Migration(migrations.Migration):
    dependencies = [("web", "0032_rls_ja_pagos"), ("crm", "0036_biblioteca_das_recrutadoras")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
