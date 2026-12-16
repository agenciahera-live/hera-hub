"""Quem cobre a gestora ausente passa a ser só uma sócia (decisão da Mariana em 16/12/2026: a recrutadora fica só com
os leads). Igual à função hera_covers de web/0006, sem o papel recrutadora. Espelha core.access.COVER_ROLES."""
from django.db import migrations

FUNC = r"""
CREATE OR REPLACE FUNCTION hera_covers(cid bigint, ag bigint) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM crm_absence a
    JOIN crm_portfolioassignment p ON p.manager_id = a.manager_id AND p.valid_to IS NULL
    WHERE p.creator_id = cid AND a.agency_id = ag AND a.cover_id = hera_uid()
      AND a.cancelled_at IS NULL AND a.day = hera_today()
      AND hera_has_role(ag, ARRAY[%s])) $$;
"""

FORWARD = FUNC % "'admin'"
REVERSE = FUNC % "'admin','recrutadora'"


class Migration(migrations.Migration):
    dependencies = [("web", "0027_rls_leads")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
