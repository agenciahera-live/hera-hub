"""Segurança no banco para o "Sobre mim" do Perfil (avaliação da Mariana de 02/12/2026, item 11).

crm_aboutanswer: as respostas são do criador. Só ele grava (e o sistema, para a LGPD). Leem: ele, a gestora da
carteira, a gestora parceira do grupo e as sócias (hera_staff_can_edit). Recrutadora, financeiro e analista não leem.
Um criador nunca lê as respostas de outro. Apagar também pode a sócia, porque o Django apaga as respostas junto quando
ela exclui um criador.

crm_aboutquestion (as perguntas) não tem dado de criador: fica sem RLS, como as outras configurações.
"""
from django.db import migrations

T = "crm_aboutanswer"
OWN = "(hera_is_own(creator_id) OR hera_is_system())"
DEL = ("(hera_is_own(creator_id) OR hera_is_system() OR EXISTS (SELECT 1 FROM crm_creator c "
       "WHERE c.id = creator_id AND hera_has_role(c.agency_id, ARRAY['admin'])))")

FORWARD = f"""
ALTER TABLE {T} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {T} FORCE ROW LEVEL SECURITY;
CREATE POLICY {T}_select ON {T} FOR SELECT USING (hera_is_own(creator_id) OR hera_staff_can_edit(creator_id));
CREATE POLICY {T}_insert ON {T} FOR INSERT WITH CHECK {OWN};
CREATE POLICY {T}_update ON {T} FOR UPDATE USING {OWN} WITH CHECK {OWN};
CREATE POLICY {T}_delete ON {T} FOR DELETE USING {DEL};
"""

REVERSE = "".join(f"DROP POLICY IF EXISTS {T}_{op} ON {T};\n" for op in ("select", "insert", "update", "delete")) + \
    f"ALTER TABLE {T} DISABLE ROW LEVEL SECURITY;\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0023_rls_gestora_parceira"), ("crm", "0022_sobre_mim")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
