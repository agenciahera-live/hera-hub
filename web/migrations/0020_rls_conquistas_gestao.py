"""Segurança no banco para a gestão das conquistas (passo 5.3, etapa e).

- crm_shippingaddress (endereço para troféu e placa): as mesmas regras do Pix. Só o próprio criador grava e apaga;
  leem ele, as sócias e o financeiro. A gestora nunca. A anonimização (sistema) apaga.
- crm_referralexclusion ("Fora do Indique e ganhe"): lê quem vê o criador (inclusive ele mesmo, para o app esconder a
  área; a tela não mostra a marcação); só as sócias (e o sistema) gravam.
- engage_achievementrequest (conquista especial e marco antigo): lê a gestão que vê o criador; propõe quem edita o
  criador; só as sócias e o sistema mudam; ninguém apaga pelo app. O criador nunca lê.
"""
from django.db import migrations

SYS = "hera_is_system()"


def _role(roles):
    arr = ",".join(f"'{r}'" for r in roles)
    return f"EXISTS (SELECT 1 FROM crm_creator c WHERE c.id = creator_id AND hera_has_role(c.agency_id, ARRAY[{arr}]))"


MONEY = _role(["admin", "financeiro"])
ADMIN = _role(["admin"])


def _enable(t):
    return f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;\nALTER TABLE {t} FORCE ROW LEVEL SECURITY;\n"


FORWARD = (
    _enable("crm_shippingaddress")
    + f"""
CREATE POLICY crm_shippingaddress_select ON crm_shippingaddress FOR SELECT USING ({SYS} OR hera_is_own(creator_id) OR {MONEY});
CREATE POLICY crm_shippingaddress_insert ON crm_shippingaddress FOR INSERT WITH CHECK ({SYS} OR hera_is_own(creator_id));
CREATE POLICY crm_shippingaddress_update ON crm_shippingaddress FOR UPDATE USING ({SYS} OR hera_is_own(creator_id))
  WITH CHECK ({SYS} OR hera_is_own(creator_id));
CREATE POLICY crm_shippingaddress_delete ON crm_shippingaddress FOR DELETE USING ({SYS} OR hera_is_own(creator_id));
"""
    + _enable("crm_referralexclusion")
    + f"""
CREATE POLICY crm_referralexclusion_select ON crm_referralexclusion FOR SELECT USING ({SYS} OR hera_can_view(creator_id));
CREATE POLICY crm_referralexclusion_insert ON crm_referralexclusion FOR INSERT WITH CHECK ({SYS} OR {ADMIN});
CREATE POLICY crm_referralexclusion_update ON crm_referralexclusion FOR UPDATE USING ({SYS} OR {ADMIN}) WITH CHECK ({SYS} OR {ADMIN});
CREATE POLICY crm_referralexclusion_delete ON crm_referralexclusion FOR DELETE USING ({SYS});
"""
    + _enable("engage_achievementrequest")
    + f"""
CREATE POLICY engage_achievementrequest_select ON engage_achievementrequest FOR SELECT USING ({SYS} OR hera_staff_can_view(creator_id));
CREATE POLICY engage_achievementrequest_insert ON engage_achievementrequest FOR INSERT WITH CHECK ({SYS} OR hera_staff_can_edit(creator_id));
CREATE POLICY engage_achievementrequest_update ON engage_achievementrequest FOR UPDATE USING ({SYS} OR {ADMIN}) WITH CHECK ({SYS} OR {ADMIN});
CREATE POLICY engage_achievementrequest_delete ON engage_achievementrequest FOR DELETE USING ({SYS});
"""
)

REVERSE = ""
for t in ("crm_shippingaddress", "crm_referralexclusion", "engage_achievementrequest"):
    REVERSE += "".join(f"DROP POLICY IF EXISTS {t}_{op} ON {t};\n" for op in ("select", "insert", "update", "delete"))
    REVERSE += f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY;\n"


class Migration(migrations.Migration):
    dependencies = [("web", "0019_rls_premios_do_criador"), ("crm", "0020_conquistas_gestao"),
                    ("engage", "0032_conquistas_gestao")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
