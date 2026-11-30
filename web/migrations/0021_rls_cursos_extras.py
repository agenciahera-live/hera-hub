"""Segurança no banco para os lotes de cursos extras (passo 5.4).

engage_extrareleasebatch não tem dado de criador (só o curso, os filtros e quantos receberam). Leem e criam as
sócias e as gestoras da agência; desfaz (update) quem criou o lote ou uma sócia; ninguém apaga pelo app.
As liberações em si continuam em engage_modulerelease, com as regras de web/migrations/0007 (só quem edita o criador
grava; a gestora só libera para a carteira dela).
"""
from django.db import migrations

T = "engage_extrareleasebatch"
STAFF = "hera_has_role(agency_id, ARRAY['admin','gestora'])"
ADMIN = "hera_has_role(agency_id, ARRAY['admin'])"

FORWARD = f"""
ALTER TABLE {T} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {T} FORCE ROW LEVEL SECURITY;
CREATE POLICY {T}_select ON {T} FOR SELECT USING (hera_is_system() OR {STAFF});
CREATE POLICY {T}_insert ON {T} FOR INSERT WITH CHECK (hera_is_system() OR {STAFF});
CREATE POLICY {T}_update ON {T} FOR UPDATE USING (hera_is_system() OR {ADMIN} OR ({STAFF} AND created_by_id = hera_uid()))
  WITH CHECK (hera_is_system() OR {ADMIN} OR ({STAFF} AND created_by_id = hera_uid()));
CREATE POLICY {T}_delete ON {T} FOR DELETE USING (hera_is_system());
"""

REVERSE = "".join(f"DROP POLICY IF EXISTS {T}_{op} ON {T};\n" for op in ("select", "insert", "update", "delete")) + \
    f"ALTER TABLE {T} DISABLE ROW LEVEL SECURITY;\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0020_rls_conquistas_gestao"), ("engage", "0034_cursos_extras")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
