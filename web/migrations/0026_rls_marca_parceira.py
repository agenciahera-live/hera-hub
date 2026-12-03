"""Segurança no banco para a marca do grupo parceiro (logo e cor do app; pedido de 03/12/2026).

core_partnerbrand não tem dado de criador, mas só pode ser mudada por quem cuida do grupo:
- grava (criar, mudar, apagar): a sócia da agência ou a gestora parceira daquele grupo (hera_partner_manager_of);
- lê: quem é da agência (equipe e criadores com acesso ao app), para o app mostrar o logo e a cor.
Uma gestora parceira nunca muda a marca de outro grupo, nem pelo banco.
"""
from django.db import migrations

T = "core_partnerbrand"
WRITE = "(hera_is_system() OR hera_has_role(agency_id, ARRAY['admin']) OR hera_partner_manager_of(agency_id, partner_group_id))"
READ = ("(hera_is_system() OR EXISTS (SELECT 1 FROM core_membership m "
        "WHERE m.user_id = hera_uid() AND m.agency_id = agency_id AND m.active))")

FORWARD = f"""
ALTER TABLE {T} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {T} FORCE ROW LEVEL SECURITY;
CREATE POLICY {T}_select ON {T} FOR SELECT USING {READ};
CREATE POLICY {T}_insert ON {T} FOR INSERT WITH CHECK {WRITE};
CREATE POLICY {T}_update ON {T} FOR UPDATE USING {WRITE} WITH CHECK {WRITE};
CREATE POLICY {T}_delete ON {T} FOR DELETE USING {WRITE};
"""

REVERSE = "".join(f"DROP POLICY IF EXISTS {T}_{op} ON {T};\n" for op in ("select", "insert", "update", "delete")) + \
    f"ALTER TABLE {T} DISABLE ROW LEVEL SECURITY;\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0025_rls_um_a_um_marcado"), ("core", "0022_marca_parceira")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
