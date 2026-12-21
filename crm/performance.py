"""Performance das recrutadoras (etapa 4, 21/12/2026; só sócias).

Junta o que já chega ao app, sem tabela nova: leads e atendimentos (crm/leads.py), recrutas, avaliados e convites do
Backstage (crm/recruitment.py) e o funil da Julia. Regras:

- Quem recrutou = o e-mail de convite no Backstage (`RecruitAttribution`); a origem vem do lead no app.
- Origens (decisão da Mariana de 21/12/2026): **recrutamento receptivo** (leads recebidos com telefone: conta oficial e Julia, os canais da rotina),
  **recrutamento ativo** (conta de TikTok da recrutadora, Instagram, outro), **indicação** à parte, **sem lead no
  app** e **outras origens** (parceiras e Ana, que não contam para recrutadora).
- Conversão por coorte: leads com atendimento iniciado no período que viraram recruta em até
  `perf_conversion_window_days` (30) dias; o período recente aparece "em andamento".
- Retenção: qualificado que fez pelo menos `perf_retention_min_valid_days` (1) dia válido no mês seguinte.
- Ordem fixa (por nome e por origem), nunca por resultado: não existe ranking. Sem telefone, código ou observação.
"""
import datetime as dt

from django.utils import timezone

from core.models import AgencySettings, Membership, Role

from .closing import month_end, next_month, rule_for, utc_date
from .leads import current, recruiter_name, with_attendances
from .models import (BackstageInvite, CommissionRule, CreatorEvaluation, JuliaFunnelDay, Lead, LeadContact, LeadEvent, RecruitAttribution,
                     RecruitMonth)
from .recruitment import agents

ORIGINS = ["receptivo", "ativo", "indicacao", "sem_lead"]
ORIGIN_LABEL = {"receptivo": "Recrutamento receptivo (leads recebidos com telefone)", "ativo": "Recrutamento ativo", "indicacao": "Indicação",
                "sem_lead": "Sem lead no app", "outras": "Outras origens (parceiras e Ana)"}
TEST_STATUSES = {"live_teste_agendada", "fez_live_teste", "agenciado"}


def origin_of(channel):
    if channel is None:
        return "sem_lead"
    if channel.routine_only or channel.code in ("conta_oficial", "julia"):
        return "receptivo"
    return "indicacao" if channel.code == "indicacao" else "ativo"


def pct(part, whole):
    return round(100 * part / whole) if whole else None


def recruiters(agency):
    return [m.user for m in Membership.objects.filter(agency=agency, role=Role.RECRUTADORA, active=True)
            .select_related("user").order_by("user__first_name", "user__email")]


def _blank():
    return {"leads": 0, "primeiro_contato": 0, "conversa": 0, "convites": 0, "live_teste": 0, "whatsapp": 0,
            "convertidos": 0, "recrutas": 0, "primeira_live": 0, "qualificados": 0, "graduados": 0, "saidas_30d": 0,
            "dias_ate_entrada": []}


def build(agency, start, end, recruiter_id=None, origin=None, today=None):
    """Todos os números da tela (e da planilha) para o período [start, end]."""
    from .invites import sent_by_username

    today = today or timezone.localdate()
    st = AgencySettings.objects.get(agency=agency)
    # análise: antes da primeira regra (12/2026 na Hera), vale a primeira para medir a graduação (80 mil num mês)
    rule = rule_for(agency, start) or rule_for(agency, end) or CommissionRule.objects.filter(agency=agency).order_by("valid_from").first()
    people = recruiters(agency)
    if recruiter_id:
        people = [u for u in people if str(u.pk) == str(recruiter_id)]
    ids = {u.pk for u in people}
    window = st.perf_conversion_window_days

    # ---------------------------------------------------------------- leads e atendimentos
    leads = list(with_attendances(Lead.objects.filter(agency=agency).select_related("creator")))
    phones = set(LeadContact.objects.filter(agency=agency).exclude(whatsapp="").values_list("lead_id", flat=True))
    sent = sent_by_username(agency)
    tested = set(LeadEvent.objects.filter(agency=agency, kind="status", new__in=TEST_STATUSES)
                 .values_list("attendance_id", flat=True))
    lead_by_tid, lead_by_user = {}, {}
    for lead in leads:
        if lead.creator_id:
            lead_by_tid[lead.creator.tiktok_id] = lead
        if lead.username:
            lead_by_user[lead.username.lower()] = lead

    cells = {}  # (recruiter_id, origem) → números

    def cell(rid, org):
        return cells.setdefault((rid, org), _blank())

    weeks = {}  # semana (segunda-feira) → origem → [leads com WhatsApp, convertidos]
    first_contact_hours = {}
    for lead in leads:
        for a in lead.attendances.all():
            if not (start <= a.started_on <= end) or a.recruiter_id not in ids:
                continue
            org = origin_of(a.channel)
            if origin and org != origin:
                continue
            c = cell(a.recruiter_id, org)
            c["leads"] += 1
            if a.first_contact_at:
                c["primeiro_contato"] += 1
                first_contact_hours.setdefault(a.recruiter_id, []).append(
                    max((a.first_contact_at - a.created_at).total_seconds(), 0) / 3600)
            if a.reached_conversation:
                c["conversa"] += 1
            sent_on = sent.get(lead.username.lower()) if lead.username else None
            if sent_on and a.started_on <= sent_on and (a.ended_on is None or sent_on <= a.ended_on):
                c["convites"] += 1
            if a.pk in tested or a.status in TEST_STATUSES:
                c["live_teste"] += 1
            converted = bool(lead.agenciado_on and 0 <= (lead.agenciado_on - a.started_on).days <= window)
            if converted:
                c["convertidos"] += 1
            if lead.pk in phones:
                c["whatsapp"] += 1
                wk = a.started_on - dt.timedelta(days=a.started_on.weekday())
                w = weeks.setdefault(wk, {}).setdefault(org, [0, 0])
                w[0] += 1
                w[1] += converted

    # ---------------------------------------------------------------- recrutas do Backstage
    atts = list(RecruitAttribution.objects.filter(agency=agency).select_related("creator"))
    months = {}
    for r in RecruitMonth.objects.filter(agency=agency):
        months.setdefault(r.tiktok_id, []).append(r)
    evals = {}
    for e in CreatorEvaluation.objects.filter(agency=agency):
        evals.setdefault(e.tiktok_id, []).append(e)
    exits = {}
    for inv in BackstageInvite.objects.filter(agency=agency, status__in=["saiu", "removido"]).exclude(left_on=None):
        exits[inv.tiktok_id or inv.username.lower()] = inv.left_on
    recruit_rows = []
    for att in atts:
        joined = utc_date(att.joined_at)
        if not joined or not (start <= joined <= end):
            continue
        if att.status == "recrutadora" and att.recruiter_id in ids:
            rid = att.recruiter_id
        elif att.status == "fora" and not recruiter_id:
            rid = None  # outras origens: linha à parte
        else:
            continue
        lead = lead_by_tid.get(att.tiktok_id) or (lead_by_user.get(att.username.lower()) if att.username else None)
        lead_att = current(lead) if lead else None
        org = "outras" if rid is None else origin_of(lead_att.channel if lead_att else None)
        if origin and org != origin:
            continue
        rows = months.get(att.tiktok_id, [])
        entry = next((m for m in rows if m.month == joined.replace(day=1)), None)
        first_live = bool(entry and entry.lives > 0)
        qualified = any(e.qualified for e in evals.get(att.tiktok_id, []))
        last_day = joined + dt.timedelta(days=(rule.c3_window_days if rule else 90) - 1)
        graduated = bool(rule) and any(m.diamonds >= rule.c3_diamonds and joined.replace(day=1) <= m.month <= last_day
                                       for m in rows)
        left_on = exits.get(att.tiktok_id) or exits.get((att.username or "").lower()) or next(
            (e.left_on for e in evals.get(att.tiktok_id, []) if e.left_on), None)
        c = cell(rid, org)
        c["recrutas"] += 1
        c["primeira_live"] += first_live
        c["qualificados"] += qualified
        c["graduados"] += graduated
        if left_on and (left_on - joined).days <= 30:
            c["saidas_30d"] += 1
        if lead_att:
            first = lead.attendances.all()[0]
            c["dias_ate_entrada"].append((joined - first.started_on).days)
        recruit_rows.append({"att": att, "rid": rid, "org": org, "joined": joined, "creator": att.creator,
                             "first_live": first_live})

    # ---------------------------------------------------------------- por recrutadora e indicadores
    def total(rid):
        """Soma das origens de uma recrutadora."""
        t = _blank()
        for (r, _), c in cells.items():
            if r == rid:
                for k, v in c.items():
                    t[k] = t[k] + v
        return t

    weeks_in = max((end - start).days + 1, 1) / 7
    still_open = end + dt.timedelta(days=window) > today
    by_recruiter = []
    for u in people:
        t = total(rid=u.pk)
        mine = [x for x in recruit_rows if x["rid"] == u.pk]
        by_recruiter.append({"user": u, "name": recruiter_name(u), "t": t, "origins": {
            o: cells.get((u.pk, o), _blank())["recrutas"] for o in ORIGINS},
            "leads_week": round(t["leads"] / weeks_in, 1), "conversion": pct(t["convertidos"], t["leads"]),
            "first_live_3d": _first_live_3d(mine, today), "qualified": _qualified_rate(agency, start, end, u.pk),
            "retention": _retention(agency, start, end, st, u.pk, today),
            "hours_first_contact": round(sum(first_contact_hours.get(u.pk, [])) / len(first_contact_hours[u.pk]))
            if first_contact_hours.get(u.pk) else None,
            "forecast": _forecast(agency, u, today)})
    agency_t = {"qualified": _qualified_rate(agency, start, end, None), "first_live_3d": _first_live_3d(
        [x for x in recruit_rows if x["rid"] is not None], today)}

    matrix = []
    for u in people:
        for o in ORIGINS:
            c = cells.get((u.pk, o))
            if c and (c["leads"] or c["recrutas"]):
                matrix.append(_row(recruiter_name(u), ORIGIN_LABEL[o], c))
    if cells.get((None, "outras")):
        matrix.append(_row("—", ORIGIN_LABEL["outras"], cells[(None, "outras")]))

    funnels = []
    for u in people:
        t = total(rid=u.pk)
        steps = [("Lead recebido", t["leads"]), ("1º contato", t["primeiro_contato"]), ("Em conversa", t["conversa"]),
                 ("Convite enviado", t["convites"]), ("Live teste", t["live_teste"]), ("Virou recruta (lead)", t["convertidos"]),
                 ("Recrutas no Backstage", t["recrutas"]), ("1ª LIVE no mês", t["primeira_live"]),
                 ("Qualificados", t["qualificados"]), ("Graduados", t["graduados"])]
        top = max((n for _, n in steps), default=0)
        funnels.append({"name": recruiter_name(u), "steps": [{"label": s, "n": n, "width": round(100 * n / top) if top else 0}
                                                              for s, n in steps]})

    week_rows = []
    wk0 = start - dt.timedelta(days=start.weekday())
    all_weeks = [wk0 + dt.timedelta(days=7 * i) for i in range(((end - wk0).days // 7) + 1)]  # todas, mesmo as vazias
    for wk in all_weeks:
        row = {"week": wk, "values": {}}
        for o in ("receptivo", "ativo", "indicacao"):
            n, conv = weeks.get(wk, {}).get(o, [0, 0])
            row["values"][o] = {"leads": n, "conv": conv, "pct": pct(conv, n)}
        week_rows.append(row)
    julia = _julia(agency, start, end)
    return {"start": start, "end": end, "settings": st, "people": people, "by_recruiter": by_recruiter, "agency": agency_t,
            "matrix": matrix, "funnels": funnels, "weeks": week_rows, "chart": _chart(week_rows, st.perf_conversion_ref),
            "julia": julia, "progress": _progress(agency, start, end, people, today), "still_open": still_open,
            "window": window, "origin_label": ORIGIN_LABEL, "origins": ORIGINS}


def _row(name, origin_label, c):
    days = c["dias_ate_entrada"]
    return {"name": name, "origin": origin_label, **{k: v for k, v in c.items() if k != "dias_ate_entrada"},
            "conversion": pct(c["convertidos"], c["leads"]), "days_to_join": round(sum(days) / len(days)) if days else None}


def _first_live_3d(rows, today):
    """Recrutas (com o criador na base) que fizeram a 1ª LIVE em até 3 dias da entrada, entre os que já têm 3 dias."""
    base = [x for x in rows if x["creator"] is not None and (today - x["joined"]).days >= 3]
    ok = sum(1 for x in base if x["creator"].first_live_at and 0 <= (x["creator"].first_live_at - x["joined"]).days <= 3)
    return {"n": ok, "of": len(base), "pct": pct(ok, len(base))}


def _owner_of(e, table, atts_by_tid):
    agent = table["gerente"].get(e.manager_name.lower()) if e.manager_name else None
    if agent is not None and agent.kind == "recrutadora":
        return agent.recruiter_id
    att = atts_by_tid.get(e.tiktok_id)
    return att.recruiter_id if att is not None and att.status == "recrutadora" else None


def _evaluations(agency, start, end):
    first, last = start.replace(day=1), end.replace(day=1)
    return list(CreatorEvaluation.objects.filter(agency=agency, month__gte=first, month__lte=last))


def _qualified_rate(agency, start, end, rid):
    """Taxa de início de LIVE qualificada de 14 dias: qualificados ÷ avaliados nos meses do período (da agência, ou
    de uma recrutadora pelo Gerente do Backstage)."""
    evs = _evaluations(agency, start, end)
    if rid is not None:
        table = agents(agency)
        atts = {a.tiktok_id: a for a in RecruitAttribution.objects.filter(agency=agency)}
        evs = [e for e in evs if _owner_of(e, table, atts) == rid]
    ok = sum(1 for e in evs if e.qualified)
    return {"n": ok, "of": len(evs), "pct": pct(ok, len(evs))}


def _retention(agency, start, end, st, rid, today):
    """Qualificados avaliados nos meses do período que fizeram pelo menos N dias válidos no mês seguinte."""
    table = agents(agency)
    atts = {a.tiktok_id: a for a in RecruitAttribution.objects.filter(agency=agency)}
    evs = [e for e in _evaluations(agency, start, end) if e.qualified and _owner_of(e, table, atts) == rid]
    done, kept, waiting = 0, 0, 0
    for e in evs:
        nxt = next_month(e.month)
        if month_end(nxt) >= today:
            waiting += 1
            continue
        row = RecruitMonth.objects.filter(agency=agency, tiktok_id=e.tiktok_id, month=nxt).first()
        days = row.valid_days if row else None
        if days is None and e.creator_id:
            from data.models import MonthlyResult

            mr = MonthlyResult.objects.filter(creator_id=e.creator_id, month=nxt).first()
            days = mr.valid_days if mr else None
        done += 1
        kept += bool(days is not None and days >= st.perf_retention_min_valid_days)
    return {"n": kept, "of": done, "pct": pct(kept, done), "waiting": waiting}


def _forecast(agency, user, today):
    from .closing import compute
    from .leads import LeadError

    try:
        s = compute(agency, user, today.replace(day=1))
    except LeadError:
        return None
    return s["gross"]


def _julia(agency, start, end):
    days = list(JuliaFunnelDay.objects.filter(agency=agency, day__gte=start, day__lte=end))
    if not days:
        return None
    keys = [("Disparos", "sent"), ("Responderam", "replied"), ("Qualificados", "qualified"), ("Códigos", "codes"),
            ("Live teste", "test_lives"), ("Agenciados", "signed")]
    totals = [(label, sum(getattr(d, k) for d in days)) for label, k in keys]
    top = max((n for _, n in totals), default=0)
    replied = totals[1][1]
    return {"steps": [{"label": l, "n": n, "width": round(100 * n / top) if top else 0} for l, n in totals],
            "rate": pct(totals[5][1], replied)}


def _progress(agency, start, end, people, today):
    """Andamento dos leads de cada recrutadora: indicadores do lead, nunca de horário da pessoa."""
    from .leads import LIVRE, EM_ATENDIMENTO, decorate, panel

    st = AgencySettings.objects.get(agency=agency)
    now = timezone.now()
    leads = decorate(list(with_attendances(Lead.objects.filter(agency=agency))), st, today)
    freed = dict(panel(agency, start, end)["freed"])
    out = []
    for u in people:
        mine = [l for l in leads if l.att and not l.att.ended_on and l.att.recruiter_id == u.pk]
        out.append({
            "name": recruiter_name(u),
            "novo_24h": sum(1 for l in mine if l.sit == EM_ATENDIMENTO and l.att.status == "novo"
                            and (now - l.att.created_at).total_seconds() > 86400),
            "vencidos": sum(1 for l in mine if l.sit == EM_ATENDIMENTO and l.att.next_contact_on and l.att.next_contact_on < today),
            "livres": freed.get(recruiter_name(u), {}).get("livres", 0),
            "assumidos": freed.get(recruiter_name(u), {}).get("assumidos", 0),
            "parados_agora": sum(1 for l in mine if l.sit == LIVRE),
        })
    return out


def _chart(week_rows, ref):
    """Linhas da conversão semanal por origem (0 a 100%), em coordenadas de um SVG 640 × 220."""
    if not week_rows:
        return None
    w, h, left, right, top, bottom = 640, 220, 40, 110, 12, 28
    n = len(week_rows)
    xs = [left + (i * (w - left - right) / (n - 1) if n > 1 else (w - left - right) / 2) for i in range(n)]

    def y(v):
        return top + (h - top - bottom) * (1 - v / 100)

    series = []
    for idx, o in enumerate(("receptivo", "ativo", "indicacao")):
        pts = [(xs[i], y(r["values"][o]["pct"]), r) for i, r in enumerate(week_rows) if r["values"][o]["pct"] is not None]
        if not pts:
            continue
        series.append({"key": o, "slot": idx + 1, "label": {"receptivo": "Receptivo", "ativo": "Ativo", "indicacao": "Indicação"}[o],
                       "path": " ".join(f"{'M' if j == 0 else 'L'}{px:.1f},{py:.1f}" for j, (px, py, _) in enumerate(pts)),
                       "points": [{"x": round(px, 1), "y": round(py, 1), "week": r["week"], "pct": r["values"][o]["pct"],
                                   "leads": r["values"][o]["leads"], "conv": r["values"][o]["conv"]} for px, py, r in pts],
                       "last_y": round(pts[-1][1], 1), "label_x": round(pts[-1][0] + 8, 1)})
    ticks = [{"y": round(y(v), 1), "label": f"{v}%"} for v in (0, 25, 50, 75, 100)]
    xlabels = [{"x": round(xs[i], 1), "label": r["week"].strftime("%d/%m")} for i, r in enumerate(week_rows)]
    return {"w": w, "h": h, "left": left, "right": w - right, "series": series, "ticks": ticks, "xlabels": xlabels,
            "ref_y": round(y(ref), 1), "ref": ref, "bottom": h - bottom}


# ================================================================== planilha da performance
def workbook(data):
    """Excel com uma aba por bloco da tela (mesmo molde da planilha dos leads)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="EF4F9B")

    def sheet(ws, title, header, rows):
        ws.title = title
        ws.append(header)
        for r in rows:
            ws.append(r)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
        ws.freeze_panes = "A2"
        for i, col in enumerate(ws.iter_cols(min_row=1, max_row=min(ws.max_row, 200)), start=1):
            width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 45)

    st = data["settings"]
    sheet(wb.active, "Por recrutadora", ["Recrutadora", "Recrutas", "Receptivo", "Recrutamento ativo", "Indicação",
                                         "Sem lead no app", "1ª LIVE", "Qualificados", "Graduados", "Remuneração prevista (mês aberto)"],
          [[r["name"], r["t"]["recrutas"], r["origins"]["receptivo"], r["origins"]["ativo"], r["origins"]["indicacao"],
            r["origins"]["sem_lead"], r["t"]["primeira_live"], r["t"]["qualificados"], r["t"]["graduados"],
            float(r["forecast"]) if r["forecast"] is not None else None] for r in data["by_recruiter"]])
    sheet(wb.create_sheet(), "Indicadores", ["Recrutadora", f"Leads por semana (ref. {st.perf_leads_week_ref})",
                                             f"Conversão % (ref. {st.perf_conversion_ref})", f"1ª LIVE em 3 dias % (ref. {st.perf_first_live_3d_ref})",
                                             f"Qualificados 14 dias % (ref. {st.perf_qualified_ref})", "Retenção no mês seguinte %",
                                             "Horas até o 1º contato"],
          [[r["name"], r["leads_week"], r["conversion"], r["first_live_3d"]["pct"], r["qualified"]["pct"], r["retention"]["pct"],
            r["hours_first_contact"]] for r in data["by_recruiter"]]
          + [["Agência", None, None, data["agency"]["first_live_3d"]["pct"], data["agency"]["qualified"]["pct"], None, None]])
    sheet(wb.create_sheet(), "Recrutadora x origem", ["Recrutadora", "Origem", "Leads", "1º contato", "Em conversa", "Convites",
                                                      "Live teste", "Viraram recruta", "Conversão %", "Recrutas no Backstage",
                                                      "1ª LIVE", "Qualificados", "Graduados", "Dias até a entrada", "Saíram em 30 dias"],
          [[m["name"], m["origin"], m["leads"], m["primeiro_contato"], m["conversa"], m["convites"], m["live_teste"],
            m["convertidos"], m["conversion"], m["recrutas"], m["primeira_live"], m["qualificados"], m["graduados"],
            m["days_to_join"], m["saidas_30d"]] for m in data["matrix"]])
    sheet(wb.create_sheet(), "Semanas", ["Semana (segunda)", "Receptivo: leads com WhatsApp", "Receptivo: viraram recruta",
                                         "Ativo: leads com WhatsApp", "Ativo: viraram recruta", "Indicação: leads com WhatsApp",
                                         "Indicação: viraram recruta"],
          [[w["week"], w["values"]["receptivo"]["leads"], w["values"]["receptivo"]["conv"], w["values"]["ativo"]["leads"],
            w["values"]["ativo"]["conv"], w["values"]["indicacao"]["leads"], w["values"]["indicacao"]["conv"]] for w in data["weeks"]])
    sheet(wb.create_sheet(), "Funil", ["Recrutadora", "Etapa", "Quantos"],
          [[f["name"], s["label"], s["n"]] for f in data["funnels"] for s in f["steps"]])
    sheet(wb.create_sheet(), "Andamento", ["Recrutadora", "Em Novo há mais de 24h", "Próximo contato vencido",
                                           "Ficaram livres no período", "Assumidos por outra", "Parados agora"],
          [[p["name"], p["novo_24h"], p["vencidos"], p["livres"], p["assumidos"], p["parados_agora"]] for p in data["progress"]])
    if data["julia"]:
        sheet(wb.create_sheet(), "Julia", ["Etapa", "Quantos"], [[s["label"], s["n"]] for s in data["julia"]["steps"]])
    return wb


# ================================================================== cartão do Painel das sócias
def weekly_card(agency, today=None):
    """Últimos 7 dias: recrutas por recrutadora e origem, marcos do mês, leads parados e o que espera as sócias."""
    today = today or timezone.localdate()
    data = build(agency, today - dt.timedelta(days=6), today, today=today)
    from .leads import free_leads

    pending = RecruitAttribution.objects.filter(agency=agency, status__in=["pendente", "nao_mapeado"]).count()
    month = today.replace(day=1)
    qualified = CreatorEvaluation.objects.filter(agency=agency, month=month, qualified=True).count()
    return {"rows": [r for r in data["by_recruiter"]], "pending": pending, "qualified_month": qualified,
            "free": len(free_leads(agency)), "origin_label": ORIGIN_LABEL}
