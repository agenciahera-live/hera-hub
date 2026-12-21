# Etapa 3 do recrutamento (21/12/2026): a regra das comissões que vale desde o fechamento de 12/2026 e os impostos
# do RPA de 2026, em toda agência que ainda não tem (nunca sobrescreve). Os valores estão em crm/closing.py.
import datetime as dt
from decimal import Decimal

from django.db import migrations

RULE = {"valid_from": dt.date(2026, 12, 1), "note": "Regra unificada de 21/12/2026 (arquivo de regras). Os contratos "
        "assinados ainda têm o texto antigo: formalizar por aditivo."}
TAX = {"year": 2026, "inss_rate": Decimal("11"), "inss_ceiling": Decimal("8475.55"),
       "irrf_brackets": [[2428.80, 0, 0], [2826.65, 0.075, 182.16], [3751.05, 0.15, 394.16], [4664.68, 0.225, 675.49],
                         [None, 0.275, 908.73]],
       "irrf_exempt_until": Decimal("5000.00"), "reduction_fixed": Decimal("978.62"), "reduction_rate": Decimal("0.133145"),
       "reduction_until": Decimal("7350.00")}


def forward(apps, schema_editor):
    schema_editor.execute("SELECT set_config('app.system', 'on', false)")
    Agency = apps.get_model("core", "Agency")
    Rule = apps.get_model("crm", "CommissionRule")
    Tax = apps.get_model("crm", "TaxYear")
    for ag in Agency.objects.all():
        if not Rule.objects.filter(agency=ag).exists():
            Rule.objects.create(agency=ag, **RULE)
        if not Tax.objects.filter(agency=ag, year=2026).exists():
            Tax.objects.create(agency=ag, **TAX)
    schema_editor.execute("SELECT set_config('app.system', 'off', false)")


class Migration(migrations.Migration):
    dependencies = [("crm", "0032_fechamento_recrutadoras")]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
