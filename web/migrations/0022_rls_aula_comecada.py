"""Segurança no banco para "aula começada" (pedido de 01/12/2026): engage_lessonstart.

Lê quem vê o criador (ele mesmo e a gestão que o vê). Grava só o próprio criador (o play é dele) ou o sistema.
Apaga o sistema ou uma sócia. Mesmo padrão do marco da 1ª LIVE (web/migrations/0017)."""
from django.db import migrations

T = "engage_lessonstart"
WR = "(hera_is_own(creator_id) OR hera_is_system())"
DL = ("(hera_is_system() OR EXISTS (SELECT 1 FROM crm_creator c "
      "WHERE c.id = creator_id AND hera_has_role(c.agency_id, ARRAY['admin'])))")

FORWARD = f"""
ALTER TABLE {T} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {T} FORCE ROW LEVEL SECURITY;
CREATE POLICY {T}_select ON {T} FOR SELECT USING (hera_can_view(creator_id));
CREATE POLICY {T}_insert ON {T} FOR INSERT WITH CHECK {WR};
CREATE POLICY {T}_update ON {T} FOR UPDATE USING {WR} WITH CHECK {WR};
CREATE POLICY {T}_delete ON {T} FOR DELETE USING {DL};
"""

REVERSE = "".join(f"DROP POLICY IF EXISTS {T}_{op} ON {T};\n" for op in ("select", "insert", "update", "delete")) + \
    f"ALTER TABLE {T} DISABLE ROW LEVEL SECURITY;\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0021_rls_cursos_extras"), ("engage", "0035_aula_comecada")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
