"""Fechamento mensal das recrutadoras (etapa 3, 21/12/2026).

Fonte das regras: HERA\\creator-hub\\Hera hub - area recrutamento\\Regras_Fechamento_Recrutadoras_Hera.md (vale acima
do prompt). Dados: crm/recruitment.py (recrutas do mês, avaliados do mês, de quem é cada recruta), sempre pelo ID do
Backstage e em UTC.

- Fixo: proporcional no 1º mês (dias desde o início, inclusive, ÷ dias do mês).
- Comissão 1: recrutas dela que ENTRARAM no mês e fizeram LIVE no mesmo mês; faixa marginal (só a contagem N define
  o valor; a ordem da 1ª LIVE mostra quem caiu em cada faixa). Quem entrou sem LIVE no mês não conta, nem depois.
- Comissão 2: avaliados do mês com "Qualificado = Sim" e Gerente = ela (Gerente da conta principal ou sem dono: vale
  a confirmação das sócias). Uma vez por criador.
- Comissão 3: 80 mil diamantes dentro de um único mês, sem somar meses, num mês que começa dentro dos 90 dias da
  entrada (o dia da entrada é o 1º dia; o mês conta inteiro, como o troféu de graduação). Uma vez por criador.
- Ajustes das sócias (valor, percentual sobre o subtotal, comissão 2 ou 3 manual com o ID), sempre com motivo.
- Compensação: o que mudou num mês que já teve o OK entra no primeiro mês seguinte sem OK.
- Retenções: MEI nenhuma; RPA com INSS (teto), IRRF (tabela do ano com a redução) e ISS se ligado; 2 casas por etapa.

Estados: aberto (mês corrente) → aguardando o OK (do dia 2 do mês seguinte) → fechado (OK de uma sócia: retrato
imutável em RecruiterClosing.snapshot, linhas em RecruiterClosingLine) → pago.
"""
import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from core.models import AgencySettings
from core.rls import system_context

from .leads import LeadError, recruiter_name
from .models import (ClosingAdjustment, CommissionRule, CreatorEvaluation, PaidBeforeApp, RecruitAttribution,
                     RecruiterClosing, RecruiterClosingLine, RecruiterContract, RecruitMonth, TaxYear)
from .recruitment import agents

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
CLOSED = ("fechado", "pago")
FIRST_MONTH = dt.date(2026, 12, 1)  # primeiro fechamento calculado no app (os anteriores são histórico)
EXCLUDE_LABEL = {"primeira_live": "comissão 1 (1ª LIVE)", "ativo": "comissão 2 (criador ativo)", "graduacao": "comissão 3 (graduação)"}
STATE_LABEL = {"aberto": "Aberto", "dados_chegando": "Aberto (dados do mês chegando)",
               "aguardando_ok": "Aguardando o OK das sócias", "fechado": "Fechado (com o OK)", "pago": "Pago"}

# Valores iniciais (21/12/2026), carregados em toda agência nova e pela migração crm/0032.
DEFAULT_RULE = {"valid_from": FIRST_MONTH, "note": "Regra unificada de 21/12/2026 (arquivo de regras). Os contratos "
                "assinados ainda têm o texto antigo: formalizar por aditivo."}
DEFAULT_TAX_2026 = {"year": 2026, "inss_rate": Decimal("11"), "inss_ceiling": Decimal("8475.55"),
                    "irrf_brackets": [[2428.80, 0, 0], [2826.65, 0.075, 182.16], [3751.05, 0.15, 394.16],
                                      [4664.68, 0.225, 675.49], [None, 0.275, 908.73]],
                    "irrf_exempt_until": Decimal("5000.00"), "reduction_fixed": Decimal("978.62"),
                    "reduction_rate": Decimal("0.133145"), "reduction_until": Decimal("7350.00")}


def ensure_defaults(agency):
    """Regra das comissões de 12/2026 e os impostos de 2026, se ainda não existem (nunca sobrescreve)."""
    if not CommissionRule.objects.filter(agency=agency).exists():
        CommissionRule.objects.create(agency=agency, **DEFAULT_RULE)
    if not TaxYear.objects.filter(agency=agency, year=2026).exists():
        TaxYear.objects.create(agency=agency, **DEFAULT_TAX_2026)


def r2(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def month_end(month):
    return (month.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)


def next_month(month):
    return month_end(month) + dt.timedelta(days=1)


def utc_date(moment):
    return moment.astimezone(dt.timezone.utc).date() if moment else None


def rule_for(agency, month):
    return CommissionRule.objects.filter(agency=agency, valid_from__lte=month).order_by("-valid_from").first()


def tax_for(agency, year):
    return TaxYear.objects.filter(agency=agency, year=year).first()


# ================================================================== contas
def c1_unit(position, rule):
    if position <= rule.c1_free_until:
        return ZERO
    return r2(rule.c1_mid_value) if position <= rule.c1_mid_until else r2(rule.c1_high_value)


def c1_total(n, rule):
    """Faixa marginal: N = 19 → 5 × R$ 3 = R$ 15; N = 35 → 16 × R$ 3 + 5 × R$ 5 = R$ 73."""
    mid = max(0, min(n, rule.c1_mid_until) - rule.c1_free_until)
    high = max(0, n - rule.c1_mid_until)
    return r2(mid * rule.c1_mid_value + high * rule.c1_high_value)


def irrf(base, tax):
    """IRRF mensal com a redução da Lei 15.270/2025 (função `irrf` do arquivo de regras)."""
    base = Decimal(base)
    if base <= tax.irrf_exempt_until:
        return ZERO
    tax_value = ZERO
    for limit, rate, deduction in tax.irrf_brackets:
        if limit is None or base <= Decimal(str(limit)):
            tax_value = base * Decimal(str(rate)) - Decimal(str(deduction))
            break
    reduction = max(ZERO, tax.reduction_fixed - tax.reduction_rate * base) if base <= tax.reduction_until else ZERO
    return r2(max(ZERO, tax_value - reduction))


def withholdings(gross, contract, tax):
    """Retenções do mês. MEI: nenhuma. RPA: INSS (até o teto, descontada a base de outras fontes), IRRF e ISS."""
    out = {"inss": ZERO, "irrf": ZERO, "iss": ZERO, "inss_base": ZERO, "irrf_base": ZERO}
    if contract.kind != "rpa":
        return out
    if tax is None:
        raise LeadError("Faltam os impostos do RPA deste ano em Configurações → Impostos do RPA (por ano).")
    room = max(ZERO, tax.inss_ceiling - contract.other_inss_base)
    out["inss_base"] = r2(min(gross, room))
    out["inss"] = r2(out["inss_base"] * tax.inss_rate / 100)
    out["irrf_base"] = r2(gross - out["inss"])
    out["irrf"] = irrf(out["irrf_base"], tax)
    if contract.iss_withheld:
        out["iss"] = r2(gross * contract.iss_rate / 100)
    return out


def fixed_for(contract, month):
    end = month_end(month)
    if contract.start_on > end:
        return ZERO, None
    if contract.start_on > month:
        days = (end - contract.start_on).days + 1
        return r2(contract.fixed * days / end.day), f"{days}/{end.day}"
    return r2(contract.fixed), None


# ================================================================== listas de já pagos
def paid_ids(agency, kind, exclude=None):
    """IDs que já receberam a comissão 2 ("ativo") ou 3 ("graduacao") em meses fechados ou pagos (soma > 0, para
    descontar uma compensação negativa). `exclude` = um fechamento que não entra (o que está sendo recalculado)."""
    totals = {}
    qs = RecruiterClosingLine.objects.filter(agency=agency, kind=kind, closing__state__in=CLOSED).exclude(tiktok_id="")
    if exclude is not None:  # o mês recalculado e as compensações já lançadas para ele
        qs = qs.exclude(closing=exclude).exclude(compensates_month=exclude.month, closing__recruiter_id=exclude.recruiter_id)
    for tid, value in qs.values_list("tiktok_id", "value"):
        totals[tid] = totals.get(tid, ZERO) + value
    before_app = set(PaidBeforeApp.objects.filter(agency=agency, kind=kind).exclude(tiktok_id="").values_list("tiktok_id", flat=True))
    return {tid for tid, v in totals.items() if v > 0} | before_app


def find_creator_id(agency, username):
    """ID do Backstage de um @ (atual ou antigo) na base de criadores; "" se não achar."""
    from .leads import normalize_username
    from .models import Creator, CreatorUsername

    u = normalize_username(username).lstrip("@")
    if not u:
        return ""
    c = Creator.objects.filter(agency=agency, username__iexact=u).first()
    if c is None:
        old = CreatorUsername.objects.filter(creator__agency=agency, username__iexact=u).select_related("creator").first()
        c = old.creator if old else None
    return c.tiktok_id if c else ""


# ================================================================== o cálculo
def _owner_of_evaluation(e, table, atts):
    """De quem é a comissão 2 de um avaliado: o Gerente do Backstage; se for a conta principal ou sem dono, vale a
    confirmação das sócias. Devolve (user_id ou None, pendente?)."""
    agent = table["gerente"].get(e.manager_name.lower()) if e.manager_name else None
    if agent is not None and agent.kind == "recrutadora":
        return agent.recruiter_id, False
    if agent is not None and agent.kind == "outra_origem":
        return None, False
    att = atts.get(e.tiktok_id)  # conta principal ou Gerente sem dono
    if att is not None and att.status == "recrutadora":
        return att.recruiter_id, False
    if att is not None and att.status == "fora":
        return None, False
    return None, True


def compute(agency, recruiter, month, *, with_compensation=True, exclude_closing=None, today=None):
    """O demonstrativo de uma recrutadora num mês (dicionário pronto para a tela, o PDF e o retrato do OK).
    Valores em Decimal; `snapshot_of` converte para guardar. Roda no contexto de quem chama (sócia ou sistema)."""
    today = today or timezone.localdate()
    contract = RecruiterContract.objects.filter(agency=agency, recruiter=recruiter, active=True).first()
    if contract is None:
        raise LeadError("Esta recrutadora não tem contrato em Configurações → Contratos das recrutadoras.")
    end = month_end(month)
    rule = rule_for(agency, month)
    tax = tax_for(agency, month.year)
    blockers, notes, checks = [], [], []
    if rule is None:
        raise LeadError(f"Não há regra das comissões valendo em {month:%m/%Y} (Configurações → Regras das comissões).")
    fixed, fraction = fixed_for(contract, month)
    table = agents(agency)
    atts = {a.tiktok_id: a for a in RecruitAttribution.objects.filter(agency=agency)}
    mine = {tid for tid, a in atts.items() if a.status == "recrutadora" and a.recruiter_id == recruiter.pk}
    recruits = list(RecruitMonth.objects.filter(agency=agency, month=month).select_related("creator"))
    evaluations = list(CreatorEvaluation.objects.filter(agency=agency, month=month))
    if not recruits:
        blockers.append("Os recrutas do mês ainda não chegaram da rotina (porta recrutas_mes).")
    if not evaluations:
        blockers.append("Os avaliados do mês ainda não chegaram da rotina (porta atividade_criador).")
    pending = [r for r in recruits if utc_date(r.joined_at) and utc_date(r.joined_at).replace(day=1) == month
               and atts.get(r.tiktok_id) is not None and atts[r.tiktok_id].status in ("pendente", "nao_mapeado")]
    if pending:
        blockers.append(f"{len(pending)} recruta(s) do mês sem dono confirmado (conta principal ou agente não mapeado): "
                        "confirme em Recrutas do Backstage.")

    # ---- ajustes e exclusões das sócias (exclusão: o criador sai daquela comissão só neste mês, com motivo)
    adjustments = list(ClosingAdjustment.objects.filter(agency=agency, recruiter=recruiter, month=month))
    excl = {k: {a.tiktok_id: a for a in adjustments if a.kind == f"excluir_{k}"} for k in ("primeira_live", "ativo", "graduacao")}
    excluded = []

    def drop(kind, tid, username):
        a = excl[kind].get(tid)
        if a is None:
            return False
        excluded.append({"kind": kind, "label": EXCLUDE_LABEL[kind], "tiktok_id": tid, "username": username or a.username,
                         "reason": a.reason})
        return True

    # ---- comissão 1
    entered = [r for r in recruits if r.tiktok_id in mine and utc_date(r.joined_at)
               and utc_date(r.joined_at).replace(day=1) == month]
    lived = [r for r in entered if r.lives > 0 and not drop("primeira_live", r.tiktok_id, r.username)]
    lived.sort(key=lambda r: ((r.creator.first_live_at if r.creator and r.creator.first_live_at else utc_date(r.joined_at)),
                              r.joined_at, r.tiktok_id))
    c1_lines = []
    for pos, r in enumerate(lived, start=1):
        c1_lines.append({"tiktok_id": r.tiktok_id, "username": r.username, "joined": utc_date(r.joined_at),
                         "lives": r.lives, "valid_days": r.valid_days, "diamonds": r.diamonds, "position": pos,
                         "value": c1_unit(pos, rule), "dagger": atts[r.tiktok_id].by_partners})
    c1 = c1_total(len(lived), rule)
    no_live = [r.username or r.tiktok_id for r in entered if r.lives == 0]

    # ---- comissão 2
    paid_c2 = paid_ids(agency, "ativo", exclude=exclude_closing)
    paid_c3 = paid_ids(agency, "graduacao", exclude=exclude_closing)
    c2_lines, evaluated = [], []
    for e in evaluations:
        owner, is_pending = _owner_of_evaluation(e, table, atts)
        if e.qualified and is_pending:
            blockers.append(f"Avaliado {e.username or e.tiktok_id} com Gerente “{e.manager_name or '—'}” sem dono confirmado.")
            continue
        if owner != recruiter.pk:
            continue
        att = atts.get(e.tiktok_id)
        if att is not None and att.status == "recrutadora" and att.recruiter_id != recruiter.pk:
            checks.append(f"{e.username or e.tiktok_id}: Gerente é {recruiter_name(recruiter)}, mas o convite é de "
                          f"{recruiter_name(att.recruiter)} (vale o Gerente, como nas regras).")
        row = {"tiktok_id": e.tiktok_id, "username": e.username, "joined": e.joined_on, "valid_days_14d": e.valid_days_14d,
               "qualified": e.qualified, "dagger": bool(att and att.by_partners), "manual": ""}
        evaluated.append(row)
        if e.qualified and e.tiktok_id not in paid_c2 and not drop("ativo", e.tiktok_id, e.username):
            c2_lines.append({**row, "value": r2(rule.c2_value)})

    # ---- comissão 3 (um mês só, dentro dos 90 dias, mês inteiro)
    c3_lines, in_window = [], []
    for r in recruits:
        if r.tiktok_id not in mine or not r.joined_at:
            continue
        joined = utc_date(r.joined_at)
        last_day = joined + dt.timedelta(days=rule.c3_window_days - 1)
        if not (joined.replace(day=1) <= month <= last_day):
            continue
        if r.diamonds >= rule.c3_diamonds and r.tiktok_id not in paid_c3 and not drop("graduacao", r.tiktok_id, r.username):
            c3_lines.append({"tiktok_id": r.tiktok_id, "username": r.username, "joined": joined, "diamonds": r.diamonds,
                             "value": r2(rule.c3_value), "manual": ""})
        elif r.tiktok_id not in paid_c3 and r.diamonds < rule.c3_diamonds and last_day > end:
            in_window.append({"username": r.username or r.tiktok_id, "diamonds": r.diamonds, "until": last_day})

    # ---- comissões lançadas à mão pelas sócias
    for a in adjustments:
        if a.kind == "ativo" and a.tiktok_id not in paid_c2:
            c2_lines.append({"tiktok_id": a.tiktok_id, "username": a.username, "joined": None, "valid_days_14d": None,
                             "qualified": True, "dagger": False, "manual": a.reason,
                             "value": r2(a.value) if a.value else r2(rule.c2_value)})
        elif a.kind == "graduacao" and a.tiktok_id not in paid_c3:
            c3_lines.append({"tiktok_id": a.tiktok_id, "username": a.username, "joined": None, "diamonds": None,
                             "value": r2(a.value) if a.value else r2(rule.c3_value), "manual": a.reason})
    c2 = r2(sum((x["value"] for x in c2_lines), ZERO))
    c3 = r2(sum((x["value"] for x in c3_lines), ZERO))
    subtotal = r2(fixed + c1 + c2 + c3)
    adj_lines = []
    for a in adjustments:
        if a.kind == "valor":
            adj_lines.append({"label": a.reason, "calc": "", "value": r2(a.value), "id": a.pk})
        elif a.kind == "percentual":
            from .statement_pdf import money, pct

            adj_lines.append({"label": a.reason, "calc": f"{pct(a.percent)} sobre {money(subtotal)}",
                              "value": r2(subtotal * a.percent / 100), "id": a.pk})

    # ---- compensação de meses com OK
    comp_lines = compensations(agency, recruiter, month) if with_compensation else []

    graduated = {x["tiktok_id"] for x in c3_lines}
    recruits_table = [{"username": r.username or r.tiktok_id, "joined": utc_date(r.joined_at), "first_live": r.lives > 0,
                       "lives": r.lives, "valid_days": r.valid_days, "diamonds": r.diamonds, "c3": r.tiktok_id in graduated,
                       "dagger": atts[r.tiktok_id].by_partners}
                      for r in sorted(entered, key=lambda r: (r.joined_at, r.tiktok_id))]
    gross = r2(subtotal + sum((x["value"] for x in adj_lines), ZERO) + sum((x["value"] for x in comp_lines), ZERO))
    tax_out = withholdings(gross, contract, tax)
    net = r2(gross - tax_out["inss"] - tax_out["irrf"] - tax_out["iss"])
    if no_live:
        notes.append(f"Ainda não haviam aberto LIVE até {end:%d/%m}: {', '.join(no_live)} (não contam na comissão 1).")
    for w in in_window:
        notes.append(f"{w['username']} segue na janela de graduação até {w['until']:%d/%m/%Y} "
                     f"({w['diamonds']:,} diamantes no mês).".replace(",", "."))
    return {
        "agency": agency, "recruiter": recruiter, "contract": contract, "month": month, "end": end, "rule": rule,
        "tax": tax, "fixed": fixed, "fraction": fraction, "excluded": excluded, "c1": c1, "c1_n": len(lived), "c1_lines": c1_lines,
        "c2": c2, "c2_lines": c2_lines, "evaluated": evaluated, "c3": c3, "c3_lines": c3_lines,
        "adjustments": adj_lines, "compensations": comp_lines, "subtotal": subtotal, "recruits_table": recruits_table, "gross": gross, **tax_out,
        "net": net, "blockers": blockers, "notes": notes, "checks": checks, "entered": len(entered),
    }


def _snapshot_totals(closing):
    """Totais por comissão de um mês com OK, mais as compensações já lançadas para ele em meses com OK depois."""
    s = closing.snapshot or {}
    totals = {"c1": Decimal(s.get("c1", "0")),
              "ativo": {x["tiktok_id"]: Decimal(x["value"]) for x in s.get("c2_lines", []) if x.get("tiktok_id")},
              "graduacao": {x["tiktok_id"]: Decimal(x["value"]) for x in s.get("c3_lines", []) if x.get("tiktok_id")}}
    key = f"{closing.month:%Y-%m}"
    later = RecruiterClosing.objects.filter(agency=closing.agency, recruiter=closing.recruiter, month__gt=closing.month,
                                            state__in=CLOSED, source="app")
    for other in later:
        for comp in (other.snapshot or {}).get("compensations", []):
            if comp.get("of") != key:
                continue
            if comp["kind"] == "c1":
                totals["c1"] += Decimal(comp["value"])
            else:
                d = totals[comp["kind"]]
                d[comp["tiktok_id"]] = d.get(comp["tiktok_id"], ZERO) + Decimal(comp["value"])
    return totals


def compensations(agency, recruiter, month):
    """Diferenças de meses com OK (calculados no app) que mudaram depois: entram no primeiro mês seguinte sem OK."""
    out = []
    closed = list(RecruiterClosing.objects.filter(agency=agency, recruiter=recruiter, source="app", state__in=CLOSED,
                                                  month__lt=month).order_by("month"))
    closed_months = {c.month for c in closed}
    for c in closed:
        m = next_month(c.month)  # o primeiro mês depois dele que ainda não teve o OK
        while m in closed_months:
            m = next_month(m)
        if m != month:
            continue
        again = compute(agency, recruiter, c.month, with_compensation=False, exclude_closing=c)
        before = _snapshot_totals(c)
        key, label = f"{c.month:%Y-%m}", f"{c.month:%m/%Y}"
        diff = again["c1"] - before["c1"]
        if diff:
            out.append({"of": key, "kind": "c1", "tiktok_id": "", "username": "", "value": r2(diff),
                        "label": f"Compensação de {label}: comissão 1 (1ª LIVE)"})
        for kind, lines in (("ativo", again["c2_lines"]), ("graduacao", again["c3_lines"])):
            now = {x["tiktok_id"]: x for x in lines if x["tiktok_id"]}
            for tid, x in now.items():
                if tid not in before[kind]:
                    out.append({"of": key, "kind": kind, "tiktok_id": tid, "username": x["username"], "value": x["value"],
                                "label": f"Compensação de {label}: {'comissão 2' if kind == 'ativo' else 'comissão 3'} de {x['username'] or tid}"})
            for tid, value in before[kind].items():
                if value > 0 and tid not in now:
                    out.append({"of": key, "kind": kind, "tiktok_id": tid, "username": "", "value": -value,
                                "label": f"Compensação de {label}: {'comissão 2' if kind == 'ativo' else 'comissão 3'} de {tid} saiu"})
    return out


# ================================================================== retrato, estados e ações
def _json(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    return value


def snapshot_of(s):
    """O que fica guardado no OK (tudo o que o demonstrativo mostra), sem objetos do banco."""
    c, rule, tax = s["contract"], s["rule"], s["tax"]
    st = AgencySettings.objects.get(agency=s["agency"])
    keys = ("fixed", "fraction", "c1", "c1_n", "c1_lines", "c2", "c2_lines", "evaluated", "c3", "c3_lines", "adjustments",
            "compensations", "subtotal", "gross", "inss", "irrf", "iss", "inss_base", "irrf_base", "net", "notes", "entered",
            "recruits_table", "excluded")
    out = {k: _json(s[k]) for k in keys}
    out.update({
        "version": 1, "month": f"{s['month']:%Y-%m}", "end": s["end"].isoformat(), "recruiter": recruiter_name(s["recruiter"]),
        "statement_name": c.statement_name, "kind": c.kind, "contract_text": c.contract_text, "start_on": c.start_on.isoformat(),
        "fixed_full": str(c.fixed), "payment_terms": [t.strip() for t in c.payment_terms.splitlines() if t.strip()],
        "iss_withheld": c.iss_withheld, "iss_rate": str(c.iss_rate), "invite_email": _invite_email(s),
        "rule": {"valid_from": rule.valid_from.isoformat(), "c1_free_until": rule.c1_free_until, "c1_mid_until": rule.c1_mid_until,
                 "c1_mid_value": str(rule.c1_mid_value), "c1_high_value": str(rule.c1_high_value), "c2_value": str(rule.c2_value),
                 "c3_value": str(rule.c3_value), "c3_diamonds": rule.c3_diamonds, "c3_window_days": rule.c3_window_days},
        "tax": {"inss_rate": str(tax.inss_rate), "inss_ceiling": str(tax.inss_ceiling)} if tax else {},
        "legal_name": st.legal_name, "legal_cnpj": st.cnpj,
    })
    return out


def _invite_email(s):
    from .models import RecruiterAgent

    a = RecruiterAgent.objects.filter(agency=s["agency"], kind="recrutadora", recruiter=s["recruiter"], active=True).exclude(email="").first()
    return a.email if a else ""


def first_month(agency):
    """Primeiro mês calculado no app: o da primeira regra das comissões (12/2026 na Hera). Os meses antes dele foram
    pagos fora do app (decisão de 21/12/2026) e não aparecem para o OK."""
    first = CommissionRule.objects.filter(agency=agency).order_by("valid_from").values_list("valid_from", flat=True).first()
    return first.replace(day=1) if first else FIRST_MONTH


def state_of(agency, recruiter, month, today=None):
    """Estado do mês: o gravado (fechado, pago) ou o do calendário (aberto; aguardando o OK do dia 2 em diante)."""
    today = today or timezone.localdate()
    c = RecruiterClosing.objects.filter(agency=agency, recruiter=recruiter, month=month).first()
    if c is not None and c.state in CLOSED:
        return c.state, c
    current = today.replace(day=1)
    if month >= current:
        return "aberto", c
    if month == (current - dt.timedelta(days=1)).replace(day=1) and today.day < 2:
        return "dados_chegando", c
    return "aguardando_ok", c


def approve(agency, recruiter, month, user):
    """OK das sócias: grava o retrato imutável e as linhas (as listas de já pagos saem delas). Recusa se houver
    pendência, se o mês ainda não acabou ou se já teve o OK."""
    if month < first_month(agency):
        raise LeadError("Este mês foi pago fora do app: o fechamento no app começa no mês da primeira regra das comissões.")
    state, existing = state_of(agency, recruiter, month)
    if state in CLOSED:
        raise LeadError("Este mês já teve o OK. Uma correção entra como compensação no mês seguinte.")
    if state != "aguardando_ok":
        raise LeadError("O OK fica disponível a partir do dia 2 do mês seguinte.")
    s = compute(agency, recruiter, month)
    if s["blockers"]:
        raise LeadError("Antes do OK: " + " ".join(s["blockers"]))
    snap = snapshot_of(s)
    with transaction.atomic():
        closing = existing or RecruiterClosing(agency=agency, recruiter=recruiter, month=month)
        closing.state, closing.source = "fechado", "app"
        closing.rule_text = f"Regra desde {s['rule'].valid_from:%m/%Y} (arquivo de regras de 21/12/2026)"
        closing.fixed, closing.gross, closing.inss, closing.irrf, closing.iss = s["fixed"], s["gross"], s["inss"], s["irrf"], s["iss"]
        closing.withholdings = r2(s["inss"] + s["irrf"] + s["iss"])
        closing.net, closing.snapshot = s["net"], snap
        closing.closed_by, closing.closed_at = user, timezone.now()
        closing.save()
        lines = [RecruiterClosingLine(agency=agency, closing=closing, kind="primeira_live", tiktok_id=x["tiktok_id"],
                                      username=x["username"], value=x["value"], note=f"{x['position']}º no mês")
                 for x in s["c1_lines"]]
        lines += [RecruiterClosingLine(agency=agency, closing=closing, kind="ativo", tiktok_id=x["tiktok_id"],
                                       username=x["username"], value=x["value"], note=x["manual"][:300]) for x in s["c2_lines"]]
        lines += [RecruiterClosingLine(agency=agency, closing=closing, kind="graduacao", tiktok_id=x["tiktok_id"],
                                       username=x["username"], value=x["value"], note=x["manual"][:300]) for x in s["c3_lines"]]
        lines += [RecruiterClosingLine(agency=agency, closing=closing, kind="ajuste", value=x["value"], note=x["label"][:300])
                  for x in s["adjustments"]]
        lines += [RecruiterClosingLine(agency=agency, closing=closing, kind="ajuste" if x["kind"] == "c1" else x["kind"],
                                       tiktok_id=x["tiktok_id"], username=x["username"], value=x["value"], note=x["label"][:300],
                                       compensates_month=dt.date.fromisoformat(x["of"] + "-01"))
                  for x in s["compensations"]]
        RecruiterClosingLine.objects.bulk_create(lines)
    return closing


def mark_paid(closing, paid_on, document):
    if closing.state not in CLOSED:
        raise LeadError("Só um mês com o OK pode ser marcado como pago.")
    closing.state, closing.paid_on, closing.document = "pago", paid_on, (document or "").strip()[:120]
    closing.save(update_fields=["state", "paid_on", "document", "updated_at"])
    return closing


def add_adjustment(agency, recruiter, month, user, data):
    """Ajuste das sócias num mês ainda sem o OK."""
    from .recruitment import _creator_id, _money

    state, _ = state_of(agency, recruiter, month)
    if state in CLOSED:
        raise LeadError("Este mês já teve o OK: a correção entra como compensação no mês seguinte.")
    kind = data.get("tipo", "")
    reason = (data.get("motivo") or "").strip()[:300]
    if kind not in {"valor", "percentual", "ativo", "graduacao", "excluir_primeira_live", "excluir_ativo", "excluir_graduacao"}:
        raise LeadError("Escolha o tipo do ajuste.")
    if not reason:
        raise LeadError("Escreva o motivo do ajuste: ele sai no demonstrativo.")
    adj = ClosingAdjustment(agency=agency, recruiter=recruiter, month=month, kind=kind, reason=reason, created_by=user)
    if kind == "valor":
        adj.value = _money(data.get("valor"), "valor")
        if not adj.value:
            raise LeadError("Informe o valor (negativo para desconto).")
    elif kind == "percentual":
        adj.percent = _money(data.get("percentual"), "percentual")
        if not adj.percent:
            raise LeadError("Informe o percentual.")
    else:  # comissão manual ou exclusão: o criador pelo ID ou pelo @ (dados do mês ou base de criadores)
        from .leads import normalize_username

        adj.username = normalize_username(data.get("usuario"))
        adj.tiktok_id = _creator_id(data.get("creator_id"), required=False) or _id_for_month(agency, month, adj.username)
        if not adj.tiktok_id:
            raise LeadError("Informe o @ (como no Backstage) ou o ID do criador.")
        if not kind.startswith("excluir_"):
            adj.value = _money(data.get("valor"), "valor")
        elif ClosingAdjustment.objects.filter(agency=agency, recruiter=recruiter, month=month, kind=kind, tiktok_id=adj.tiktok_id).exists():
            raise LeadError("Este criador já está excluído desta comissão neste mês.")
    adj.save()
    return adj


def _id_for_month(agency, month, username):
    """ID de um @ pelos dados do mês (recrutas e avaliados) ou pela base de criadores."""
    if not username:
        return ""
    row = (RecruitMonth.objects.filter(agency=agency, month=month, username__iexact=username).first()
           or CreatorEvaluation.objects.filter(agency=agency, month=month, username__iexact=username).first())
    return row.tiktok_id if row else find_creator_id(agency, username)


def remove_adjustment(adj):
    state, _ = state_of(adj.agency, adj.recruiter, adj.month)
    if state in CLOSED:
        raise LeadError("Este mês já teve o OK: o ajuste faz parte do retrato.")
    adj.delete()


def contracts(agency):
    return list(RecruiterContract.objects.filter(agency=agency, active=True).select_related("recruiter").order_by("statement_name"))


def month_overview(agency, month, today=None):
    """Uma linha por recrutadora com contrato: estado, total e pendências (cartão do Painel e tela do fechamento)."""
    rows = []
    if month < first_month(agency):  # pago fora do app: não aparece para o OK
        return rows
    for c in contracts(agency):
        if c.start_on > month_end(month):
            continue
        state, closing = state_of(agency, c.recruiter, month, today)
        if state in CLOSED:
            rows.append({"contract": c, "state": state, "closing": closing, "gross": closing.gross, "net": closing.net,
                         "blockers": []})
            continue
        try:
            s = compute(agency, c.recruiter, month, today=today)
            rows.append({"contract": c, "state": state, "closing": closing, "gross": s["gross"], "net": s["net"],
                         "blockers": s["blockers"]})
        except LeadError as e:
            rows.append({"contract": c, "state": state, "closing": closing, "gross": None, "net": None, "blockers": [str(e)]})
    return rows


def history(agency, recruiter_id=None, year=None, today=None):
    """Todos os meses: os gravados (histórico importado e OKs do app) e os do app ainda sem OK, desde 12/2026."""
    today = today or timezone.localdate()
    rows = {}
    qs = RecruiterClosing.objects.filter(agency=agency).select_related("recruiter")
    for c in qs:
        rows[(c.recruiter_id, c.month)] = {"recruiter": c.recruiter, "month": c.month, "state": c.state, "closing": c,
                                           "source": c.source, "gross": c.gross, "net": c.net}
    for ct in contracts(agency):
        m = max(first_month(agency), ct.start_on.replace(day=1))
        while m <= today.replace(day=1):
            if (ct.recruiter_id, m) not in rows:
                state, _ = state_of(agency, ct.recruiter, m, today)
                rows[(ct.recruiter_id, m)] = {"recruiter": ct.recruiter, "month": m, "state": state, "closing": None,
                                              "source": "app", "gross": None, "net": None}
            m = next_month(m)
    out = [r for r in rows.values() if (not recruiter_id or str(r["recruiter"].pk) == str(recruiter_id))
           and (not year or r["month"].year == int(year))]
    return sorted(out, key=lambda r: (r["month"], recruiter_name(r["recruiter"])), reverse=True)


# ================================================================== para a recrutadora
def my_statements(user, agency):
    """Os meses com o OK da própria recrutadora (o RLS das tabelas é só das sócias: o serviço filtra por ela)."""
    with system_context():
        return list(RecruiterClosing.objects.filter(agency=agency, recruiter=user, state__in=CLOSED, source="app")
                    .order_by("-month"))


def my_statement(user, agency, month):
    with system_context():
        return RecruiterClosing.objects.filter(agency=agency, recruiter=user, month=month, state__in=CLOSED, source="app").first()
