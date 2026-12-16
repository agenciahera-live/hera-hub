"""Segurança no banco para a fila de convites (seção 4 dos leads; regras em crm/invites.py).

crm_leadinvite (o código de convite):
- lê: as sócias e a recrutadora que atende o lead com o mesmo @ (o convite liga ao lead pelo @);
- grava: as sócias; a recrutadora só registra ou troca o código do lead dela, e só com o convite "a enviar"
  (não marca enviado, recusado nem avisado);
- apaga: as sócias.
Gestora, analista, financeiro, conteúdo, gestora parceira, outras recrutadoras e criadores não leem nada.
A rotina grava e lê como sistema (a chave da porta vale pela agência inteira).
"""
from django.db import migrations

FORWARD = r"""
CREATE OR REPLACE FUNCTION hera_invite_owner(ag bigint, uname text) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM crm_lead l WHERE l.agency_id = ag AND lower(l.username) = lower(uname)
                 AND l.username <> '' AND l.current_recruiter_id = hera_uid()
                 AND hera_has_role(ag, ARRAY['recrutadora'])) $$;

ALTER TABLE crm_leadinvite ENABLE ROW LEVEL SECURITY;
ALTER TABLE crm_leadinvite FORCE ROW LEVEL SECURITY;
CREATE POLICY crm_leadinvite_select ON crm_leadinvite FOR SELECT USING (
  hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']) OR hera_invite_owner(agency_id, username));
CREATE POLICY crm_leadinvite_insert ON crm_leadinvite FOR INSERT WITH CHECK (
  hera_is_system() OR hera_has_role(agency_id, ARRAY['admin'])
  OR (hera_invite_owner(agency_id, username) AND created_by_id = hera_uid() AND status = 'a_enviar'
      AND marked_by_id IS NULL AND notified_at IS NULL));
CREATE POLICY crm_leadinvite_update ON crm_leadinvite FOR UPDATE
  USING (hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']) OR hera_invite_owner(agency_id, username))
  WITH CHECK (hera_is_system() OR hera_has_role(agency_id, ARRAY['admin'])
              OR (hera_invite_owner(agency_id, username) AND status = 'a_enviar' AND marked_by_id IS NULL
                  AND notified_at IS NULL));
CREATE POLICY crm_leadinvite_delete ON crm_leadinvite FOR DELETE USING (
  hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']));
"""

REVERSE = """
DROP POLICY IF EXISTS crm_leadinvite_select ON crm_leadinvite;
DROP POLICY IF EXISTS crm_leadinvite_insert ON crm_leadinvite;
DROP POLICY IF EXISTS crm_leadinvite_update ON crm_leadinvite;
DROP POLICY IF EXISTS crm_leadinvite_delete ON crm_leadinvite;
ALTER TABLE crm_leadinvite DISABLE ROW LEVEL SECURITY;
DROP FUNCTION IF EXISTS hera_invite_owner(bigint, text);
"""


class Migration(migrations.Migration):
    dependencies = [("web", "0028_cobertura_so_socias"), ("crm", "0028_convites_de_agencia")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
