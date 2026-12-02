"""Segurança no banco para o 1:1 marcado pelo criador no app (avaliação da Mariana de 02/12/2026, item 9).

crm_meetingbooking: o criador lê e marca só as próprias conversas (e cancela ou remarca); a gestão que enxerga o
criador lê; quem edita o criador (a gestora dele, a gestora parceira, as sócias) pode cancelar. Um criador nunca lê
a conversa de outro: os espaços ocupados são calculados como sistema em crm/meetings.py e só a data e a hora saem.
Apagar: sistema ou sócia.

crm_meetingslot e crm_meetingdayoff (disponibilidade da gestora): só a própria pessoa e as sócias leem e mexem. O
criador nunca lê direto (o cálculo dos espaços livres roda como sistema).
"""
from django.db import migrations

B = "crm_meetingbooking"
ADMIN_B = ("EXISTS (SELECT 1 FROM crm_creator c WHERE c.id = creator_id AND hera_has_role(c.agency_id, ARRAY['admin']))")
OWN_OR_EDIT = "(hera_is_own(creator_id) OR hera_staff_can_edit(creator_id) OR hera_is_system())"


def _staff_only(t):
    rule = "(hera_is_system() OR manager_id = hera_uid() OR hera_has_role(agency_id, ARRAY['admin']))"
    return f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {t} FORCE ROW LEVEL SECURITY;
CREATE POLICY {t}_select ON {t} FOR SELECT USING {rule};
CREATE POLICY {t}_insert ON {t} FOR INSERT WITH CHECK {rule};
CREATE POLICY {t}_update ON {t} FOR UPDATE USING {rule} WITH CHECK {rule};
CREATE POLICY {t}_delete ON {t} FOR DELETE USING {rule};
"""


FORWARD = f"""
ALTER TABLE {B} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {B} FORCE ROW LEVEL SECURITY;
CREATE POLICY {B}_select ON {B} FOR SELECT USING (hera_is_own(creator_id) OR hera_staff_can_view(creator_id) OR hera_is_system());
CREATE POLICY {B}_insert ON {B} FOR INSERT WITH CHECK (hera_is_own(creator_id) OR hera_is_system());
CREATE POLICY {B}_update ON {B} FOR UPDATE USING {OWN_OR_EDIT} WITH CHECK {OWN_OR_EDIT};
CREATE POLICY {B}_delete ON {B} FOR DELETE USING (hera_is_system() OR {ADMIN_B});
""" + _staff_only("crm_meetingslot") + _staff_only("crm_meetingdayoff")


def _reverse():
    sql = ""
    for t in (B, "crm_meetingslot", "crm_meetingdayoff"):
        sql += "".join(f"DROP POLICY IF EXISTS {t}_{op} ON {t};\n" for op in ("select", "insert", "update", "delete"))
        sql += f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY;\n"
    return sql


class Migration(migrations.Migration):
    dependencies = [("web", "0024_rls_sobre_mim"), ("crm", "0024_um_a_um_marcado_pelo_app")]
    operations = [migrations.RunSQL(FORWARD, _reverse())]
