"""Segurança no banco para os convites de agência (seção 4 dos leads; regras em crm/invites.py).

crm_leadinvite (não guarda o código do criador):
- lê: as sócias e a recrutadora que atende o lead com o mesmo @ (o convite liga ao lead pelo @);
- grava: as sócias; a recrutadora só marca "enviado" (em nome dela) ou desfaz isso, no lead dela
  (não marca recusado nem avisado);
- apaga: as sócias; a recrutadora só o convite que ela mesma criou ao marcar (é o "desfazer" dela).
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
  OR (hera_invite_owner(agency_id, username) AND created_by_id = hera_uid() AND status = 'enviado'
      AND marked_by_id = hera_uid() AND notified_at IS NULL));
CREATE POLICY crm_leadinvite_update ON crm_leadinvite FOR UPDATE
  USING (hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']) OR hera_invite_owner(agency_id, username))
  WITH CHECK (hera_is_system() OR hera_has_role(agency_id, ARRAY['admin'])
              OR (hera_invite_owner(agency_id, username) AND notified_at IS NULL
                  AND ((status = 'enviado' AND marked_by_id = hera_uid())
                       OR (status = 'a_enviar' AND marked_by_id IS NULL))));
CREATE POLICY crm_leadinvite_delete ON crm_leadinvite FOR DELETE USING (
  hera_is_system() OR hera_has_role(agency_id, ARRAY['admin'])
  OR (hera_invite_owner(agency_id, username) AND created_by_id = hera_uid()));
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
