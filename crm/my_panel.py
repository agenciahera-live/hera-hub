"""Meu painel da recrutadora (etapa 5, 21/12/2026).

Só os números dela: recrutas do mês pelo e-mail de convite, a comissão 1 em andamento, qualificados e graduados, a
prévia da remuneração do mês aberto, os indicadores dela ao lado das referências do Anexo I, um resumo dos leads e
os demonstrativos dos meses com o OK. Sem números da outra recrutadora, sem ranking, sem a configuração das regras
e sem diamantes (decisão da Mariana de 21/12/2026: "graduou: sim ou não" basta).

As tabelas do recrutamento são só das sócias no banco (RLS); este serviço roda como sistema por dentro e filtra pela
recrutadora logada. Nunca devolve dado de outra pessoa.
"""
import datetime as dt

from django.utils import timezone

from core.models import AgencySettings
from core.rls import system_context

from . import closing as CL
from .leads import EM_ATENDIMENTO, LeadError, mine
from .models import RecruiterContract


def months_for(user, agency, today=None):
    """Meses que ela pode escolher: do início do contrato (ou do primeiro mês do app) até o mês atual."""
    today = today or timezone.localdate()
    with system_context():
        contract = RecruiterContract.objects.filter(agency=agency, recruiter=user).first()
        first = CL.first_month(agency)
    start = max(first, contract.start_on.replace(day=1)) if contract else today.replace(day=1)
    out, m = [], today.replace(day=1)
    while m >= start and len(out) < 24:
        out.append(m)
        m = (m - dt.timedelta(days=1)).replace(day=1)
    return out or [today.replace(day=1)]


def build(user, agency, month, today=None):
    from . import performance as P

    today = today or timezone.localdate()
    st = AgencySettings.objects.get(agency=agency)
    with system_context():
        state, closing = CL.state_of(agency, user, month, today)
        try:
            s = CL.compute(agency, user, month, today=today)
        except LeadError:
            s = None
        perf = P.build(agency, month, min(CL.month_end(month), today), recruiter_id=user.pk, today=today)
        statements = CL.my_statements(user, agency)
    rule = s["rule"] if s else None
    recruits = []
    if s:
        for r in s["recruits_table"]:
            recruits.append({"username": r["username"], "joined": r["joined"], "first_live": r["first_live"],
                             "lives": r["lives"], "valid_days": r["valid_days"], "c3": r["c3"]})
    band = None
    if s and rule:  # texto de fato, sem cobrança
        n = s["c1_n"]
        if n <= rule.c1_free_until:
            band = f"faixa do 1º ao {rule.c1_free_until}º (R$ 0,00 cada). A faixa seguinte começa no {rule.c1_free_until + 1}º criador."
        elif n <= rule.c1_mid_until:
            band = (f"faixa do {rule.c1_free_until + 1}º ao {rule.c1_mid_until}º. "
                    f"A faixa seguinte começa no {rule.c1_mid_until + 1}º criador.")
        else:
            band = f"faixa do {rule.c1_mid_until + 1}º em diante."
    me = perf["by_recruiter"][0] if perf["by_recruiter"] else None
    leads = mine(user, agency)
    summary = {
        "novos": sum(1 for l in leads if l.att and l.att.status == "novo" and l.sit == EM_ATENDIMENTO),
        "hoje": sum(1 for l in leads if l.due),
        "perto": sum(1 for l in leads if l.warn),
    }
    return {
        "month": month, "state": state, "open": state in ("aberto", "dados_chegando"), "closed": state in CL.CLOSED,
        "s": s, "recruits": recruits, "band": band, "me": me, "settings": st, "leads": summary,
        "statements": statements, "has_contract": s is not None,
        "qualified_n": len([x for x in (s["evaluated"] if s else []) if x["qualified"]]),
        "graduated_n": len(s["c3_lines"]) if s else 0,
    }
