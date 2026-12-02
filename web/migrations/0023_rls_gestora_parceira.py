"""Segurança no banco para a gestora parceira (etapa 6; decisões da Mariana de 02/12/2026: 1A, 2A, 3A).

1. hera_partner_managed(pg): o grupo parceiro tem gestora parceira ativa.
2. hera_partner_manager_of(ag, pg): quem está logado é gestora parceira ativa desse grupo.
3. A gestora parceira vê e edita o grupo inteiro dela (1A), como a gestora da carteira: contato, nota, 1:1, código de
   acesso, Hera Academy, batalhas. O que é só da Hera (premiações, Indique e ganhe, painel) continua barrado nas telas
   e, onde já era, no banco (Pix, valores do Indique e ganhe e posição em campanha seguem as regras de antes).
4. Grupo com gestora parceira: as gestoras da Hera deixam de ver e de editar esses criadores, mesmo com carteira, e quem
   cobre uma gestora ausente também não os vê (2A). As sócias, o financeiro e a analista continuam vendo.
5. hera_staff_edits ganha o grupo como terceiro argumento (a versão de dois argumentos é apagada para não sobrar uma
   regra antiga sem a exceção acima).
"""
from django.db import migrations

FORWARD = r"""
CREATE OR REPLACE FUNCTION hera_partner_managed(pg bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT pg IS NOT NULL AND EXISTS (
    SELECT 1 FROM core_membership m WHERE m.partner_group_id = pg AND m.role = 'gestor_parceira' AND m.active) $$;

CREATE OR REPLACE FUNCTION hera_partner_manager_of(ag bigint, pg bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT pg IS NOT NULL AND EXISTS (
    SELECT 1 FROM core_membership m WHERE m.user_id = hera_uid() AND m.agency_id = ag AND m.active
      AND m.role = 'gestor_parceira' AND m.partner_group_id = pg) $$;

CREATE OR REPLACE FUNCTION hera_staff_sees(cid bigint, ag bigint, recruiter bigint, pg bigint) RETURNS boolean
LANGUAGE sql STABLE AS $$
  SELECT hera_is_system()
      OR hera_has_role(ag, ARRAY['admin','analista','financeiro'])
      OR (hera_has_role(ag, ARRAY['gestora']) AND NOT hera_partner_managed(pg) AND EXISTS (
            SELECT 1 FROM crm_portfolioassignment p
            WHERE p.creator_id = cid AND p.manager_id = hera_uid() AND p.valid_to IS NULL))
      OR (hera_has_role(ag, ARRAY['recrutadora']) AND recruiter = hera_uid())
      OR hera_partner_manager_of(ag, pg)
      OR (NOT hera_partner_managed(pg) AND hera_covers(cid, ag)) $$;

CREATE OR REPLACE FUNCTION hera_staff_edits(cid bigint, ag bigint, pg bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT hera_is_system()
      OR hera_has_role(ag, ARRAY['admin'])
      OR (hera_has_role(ag, ARRAY['gestora']) AND NOT hera_partner_managed(pg) AND EXISTS (
            SELECT 1 FROM crm_portfolioassignment p
            WHERE p.creator_id = cid AND p.manager_id = hera_uid() AND p.valid_to IS NULL))
      OR hera_partner_manager_of(ag, pg) $$;

CREATE OR REPLACE FUNCTION hera_staff_can_edit(cid bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM crm_creator c WHERE c.id = cid AND hera_staff_edits(c.id, c.agency_id, c.partner_group_id)) $$;

CREATE OR REPLACE FUNCTION hera_staff_can_contact(cid bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM crm_creator c WHERE c.id = cid
                 AND (hera_staff_edits(c.id, c.agency_id, c.partner_group_id)
                      OR (NOT hera_partner_managed(c.partner_group_id) AND hera_covers(c.id, c.agency_id)))) $$;

ALTER POLICY creator_update ON crm_creator
  USING (user_id = hera_uid() OR hera_staff_edits(id, agency_id, partner_group_id))
  WITH CHECK (user_id = hera_uid() OR hera_staff_edits(id, agency_id, partner_group_id));

DROP FUNCTION IF EXISTS hera_staff_edits(bigint, bigint);
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION hera_staff_edits(cid bigint, ag bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT hera_is_system()
      OR hera_has_role(ag, ARRAY['admin'])
      OR (hera_has_role(ag, ARRAY['gestora']) AND EXISTS (
            SELECT 1 FROM crm_portfolioassignment p
            WHERE p.creator_id = cid AND p.manager_id = hera_uid() AND p.valid_to IS NULL)) $$;

ALTER POLICY creator_update ON crm_creator
  USING (user_id = hera_uid() OR hera_staff_edits(id, agency_id))
  WITH CHECK (user_id = hera_uid() OR hera_staff_edits(id, agency_id));

CREATE OR REPLACE FUNCTION hera_staff_can_edit(cid bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM crm_creator c WHERE c.id = cid AND hera_staff_edits(c.id, c.agency_id)) $$;

CREATE OR REPLACE FUNCTION hera_staff_can_contact(cid bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM crm_creator c WHERE c.id = cid
                 AND (hera_staff_edits(c.id, c.agency_id) OR hera_covers(c.id, c.agency_id))) $$;

CREATE OR REPLACE FUNCTION hera_staff_sees(cid bigint, ag bigint, recruiter bigint, pg bigint) RETURNS boolean
LANGUAGE sql STABLE AS $$
  SELECT hera_is_system()
      OR hera_has_role(ag, ARRAY['admin','analista','financeiro'])
      OR (hera_has_role(ag, ARRAY['gestora']) AND EXISTS (
            SELECT 1 FROM crm_portfolioassignment p
            WHERE p.creator_id = cid AND p.manager_id = hera_uid() AND p.valid_to IS NULL))
      OR (hera_has_role(ag, ARRAY['recrutadora']) AND recruiter = hera_uid())
      OR (pg IS NOT NULL AND EXISTS (
            SELECT 1 FROM core_membership m WHERE m.user_id = hera_uid() AND m.agency_id = ag
              AND m.active AND m.role = 'gestor_parceira' AND m.partner_group_id = pg))
      OR hera_covers(cid, ag) $$;

DROP FUNCTION IF EXISTS hera_staff_edits(bigint, bigint, bigint);
DROP FUNCTION IF EXISTS hera_partner_manager_of(bigint, bigint);
DROP FUNCTION IF EXISTS hera_partner_managed(bigint);
"""


class Migration(migrations.Migration):
    dependencies = [("web", "0022_rls_aula_comecada")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
