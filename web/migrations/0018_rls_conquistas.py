"""Segurança no banco para as conquistas (etapa 5, passo 5.3).

O criador lê só as dele e a gestão, as dos criadores que ela vê (hera_can_view, como nas outras tabelas do criador).
Só o sistema grava: o cálculo roda na rotina diária, e o que a gestão registra (marco antigo, conquista especial)
passa por serviço que roda como sistema. Ninguém apaga uma conquista pelo app (só o sistema, para a LGPD)."""
from django.db import migrations

T = "engage_achievement"
SYS = "(hera_is_system())"

FORWARD = f"""
ALTER TABLE {T} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {T} FORCE ROW LEVEL SECURITY;
CREATE POLICY {T}_select ON {T} FOR SELECT USING (hera_can_view(creator_id));
CREATE POLICY {T}_insert ON {T} FOR INSERT WITH CHECK {SYS};
CREATE POLICY {T}_update ON {T} FOR UPDATE USING {SYS} WITH CHECK {SYS};
CREATE POLICY {T}_delete ON {T} FOR DELETE USING {SYS};
"""

REVERSE = "".join(f"DROP POLICY IF EXISTS {T}_{op} ON {T};\n" for op in ("select", "insert", "update", "delete")) + \
    f"ALTER TABLE {T} DISABLE ROW LEVEL SECURITY;\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0017_rls_marco_da_primeira_live"), ("engage", "0031_conquistas")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
