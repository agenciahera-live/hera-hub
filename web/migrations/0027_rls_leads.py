"""Segurança no banco para os leads de recrutamento (16/12/2026; regras em crm/leads.py).

- crm_lead e crm_leadattendance: leem as sócias e as recrutadoras da agência (para saber de quem é um @ e ver os leads
  livres); grava a sócia, ou a recrutadora no que é dela (recrutadora atual do lead / do atendimento).
- crm_leadcontact (telefone) e crm_leadnote (observações): só a sócia e a recrutadora que atende o lead agora
  (crm_lead.current_recruiter_id). Quem assumiu passa a ver as observações antigas; quem perdeu o lead deixa de ver.
  Observação nunca muda; só a sócia apaga (junto com o lead).
- crm_leadevent (histórico): lê a sócia e a recrutadora que atende; nunca muda.
- crm_leadchannel: lê quem é da equipe da agência; grava a sócia.
Analista, financeiro, gestora, conteúdo, gestora parceira e criadores não leem nada disso.
"""
from django.db import migrations

FUNCTIONS = r"""
CREATE OR REPLACE FUNCTION hera_lead_team(ag bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT hera_is_system() OR hera_has_role(ag, ARRAY['admin','recrutadora']) $$;

CREATE OR REPLACE FUNCTION hera_lead_owner(lid bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM crm_lead l WHERE l.id = lid AND l.current_recruiter_id = hera_uid()
                 AND hera_has_role(l.agency_id, ARRAY['recrutadora'])) $$;
"""

ADMIN = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']))"
OWN_LEAD = f"({ADMIN} OR (hera_has_role(agency_id, ARRAY['recrutadora']) AND current_recruiter_id = hera_uid()))"
OWN_ATT = f"({ADMIN} OR (hera_has_role(agency_id, ARRAY['recrutadora']) AND recruiter_id = hera_uid()))"
OWNER = f"({ADMIN} OR hera_lead_owner(lead_id))"
SYSTEM = "hera_is_system()"


def policies(table, select, insert, update, delete):
    return f"""
ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
CREATE POLICY {table}_select ON {table} FOR SELECT USING {select};
CREATE POLICY {table}_insert ON {table} FOR INSERT WITH CHECK {insert};
CREATE POLICY {table}_update ON {table} FOR UPDATE USING {update} WITH CHECK {update};
CREATE POLICY {table}_delete ON {table} FOR DELETE USING {delete};
"""


TABLES = {
    "crm_lead": ("(hera_lead_team(agency_id))", OWN_LEAD, OWN_LEAD, ADMIN),
    "crm_leadattendance": ("(hera_lead_team(agency_id))", OWN_ATT, OWN_ATT, ADMIN),
    "crm_leadcontact": (OWNER, OWNER, OWNER, ADMIN),
    "crm_leadnote": (OWNER, f"({ADMIN} OR (hera_lead_owner(lead_id) AND author_id = hera_uid()))", f"({SYSTEM})", ADMIN),
    "crm_leadevent": (OWNER, f"({ADMIN} OR (hera_lead_owner(lead_id) AND author_id = hera_uid()))", f"({SYSTEM})", ADMIN),
    "crm_leadchannel": ("(hera_is_system() OR EXISTS (SELECT 1 FROM core_membership m WHERE m.user_id = hera_uid() "
                        "AND m.agency_id = crm_leadchannel.agency_id AND m.active AND m.role <> 'streamer'))", ADMIN, ADMIN, ADMIN),
}

FORWARD = FUNCTIONS + "".join(policies(t, *p) for t, p in TABLES.items())
REVERSE = "".join(
    "".join(f"DROP POLICY IF EXISTS {t}_{op} ON {t};\n" for op in ("select", "insert", "update", "delete"))
    + f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY;\n" for t in TABLES
) + "DROP FUNCTION IF EXISTS hera_lead_owner(bigint);\nDROP FUNCTION IF EXISTS hera_lead_team(bigint);\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0026_rls_marca_parceira"), ("crm", "0026_canais_dos_leads")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
