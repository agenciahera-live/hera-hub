"""Telas do fechamento das recrutadoras (etapa 3, 21/12/2026; regras em crm/closing.py).

Sócias: histórico, o mês de cada recrutadora (prévia, ajustes, OK, pago), o PDF e o CSV das linhas.
Recrutadora: "Meus demonstrativos", só os meses dela que já tiveram o OK.
"""
import csv
import datetime as dt

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from core.models import Role
from crm import closing as CL
from crm.leads import LeadError, recruiter_name
from crm.models import ADJUSTMENT_KIND, ClosingAdjustment, RecruiterClosing
from crm.statement_pdf import render as render_pdf

from .views_gestao import staff_required


def _month(text):
    try:
        return dt.date.fromisoformat(f"{text}-01")
    except (TypeError, ValueError):
        raise Http404


def _recruiter(request, pk):
    contract = CL.RecruiterContract.objects.filter(agency=request.agency, recruiter_id=pk).select_related("recruiter").first()
    if contract is None:
        raise Http404
    return contract.recruiter


def _file_name(snap):
    first = (snap.get("statement_name") or "Recrutadora").split()
    name = "_".join([first[0], first[-1]] if len(first) > 1 else first)
    d = dt.date.fromisoformat(snap["month"] + "-01")
    meses = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    return f"Fechamento_{name}_{meses[d.month - 1]}-{d.year}.pdf"


def _snapshot(request, recruiter, month):
    """(retrato, é prévia?, cálculo ou None): o retrato do OK, ou a prévia calculada agora."""
    state, closing = CL.state_of(request.agency, recruiter, month)
    if state in CL.CLOSED and closing.source == "historico":
        raise LeadError("Mês pago fora do app: o demonstrativo é o PDF da época. Aqui ficam só os valores, no histórico.")
    if state in CL.CLOSED:
        return closing.snapshot, False, None, state, closing
    s = CL.compute(request.agency, recruiter, month)
    return CL.snapshot_of(s), True, s, state, closing


@staff_required(Role.ADMIN)
def closings(request):
    f = {"recrutadora": request.GET.get("recrutadora", ""), "ano": request.GET.get("ano", "")}
    year = f["ano"] if f["ano"].isdigit() else None
    rows = CL.history(request.agency, f["recrutadora"] or None, year)
    today = timezone.localdate()
    pending_month = (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    return render(request, "gestao/closings.html", {
        "nav": "closings", "rows": rows, "f": f, "contracts": CL.contracts(request.agency), "labels": CL.STATE_LABEL,
        "years": sorted({r["month"].year for r in CL.history(request.agency)}, reverse=True),
        "overview": CL.month_overview(request.agency, pending_month), "pending_month": pending_month,
    })


@staff_required(Role.ADMIN)
def closing_detail(request, pk, mes):
    recruiter, month = _recruiter(request, pk), _month(mes)
    if request.method == "POST":
        a = request.POST.get("a")
        try:
            if a == "ok":
                CL.approve(request.agency, recruiter, month, request.user)
                messages.success(request, f"OK dado ao fechamento de {month:%m/%Y} de {recruiter_name(recruiter)}. "
                                          "Ela já vê e baixa o demonstrativo.")
            elif a == "pago":
                closing = RecruiterClosing.objects.filter(agency=request.agency, recruiter=recruiter, month=month).first()
                if closing is None:
                    raise Http404
                raw = request.POST.get("pago_em") or ""
                CL.mark_paid(closing, dt.date.fromisoformat(raw) if raw else timezone.localdate(), request.POST.get("documento"))
                messages.success(request, "Pagamento registrado.")
            elif a == "ajuste":
                CL.add_adjustment(request.agency, recruiter, month, request.user, request.POST)
                messages.success(request, "Ajuste lançado. Ele entra no demonstrativo.")
            elif a == "tirar_ajuste":
                adj = ClosingAdjustment.objects.filter(agency=request.agency, recruiter=recruiter, month=month,
                                                       pk=request.POST.get("ajuste") or 0).first()
                if adj is None:
                    raise Http404
                CL.remove_adjustment(adj)
                messages.success(request, "Ajuste retirado.")
            else:
                raise Http404
        except (LeadError, ValueError) as e:
            messages.error(request, str(e))
        return redirect("g_closing", pk, mes)
    try:
        snap, draft, s, state, closing = _snapshot(request, recruiter, month)
    except LeadError as e:
        messages.error(request, str(e))
        return redirect("g_closings")
    return render(request, "gestao/closing.html", {
        "nav": "closings", "recruiter": recruiter, "month": month, "mes": mes, "snap": snap, "draft": draft, "state": state,
        "state_label": CL.STATE_LABEL[state], "closing": closing, "blockers": s["blockers"] if s else [],
        "checks": s["checks"] if s else [], "adjustments": list(ClosingAdjustment.objects.filter(
            agency=request.agency, recruiter=recruiter, month=month)) if draft else [],
        "adjustment_kinds": ADJUSTMENT_KIND, "today": timezone.localdate().isoformat(),
    })


@staff_required(Role.ADMIN)
def closing_pdf(request, pk, mes):
    recruiter, month = _recruiter(request, pk), _month(mes)
    try:
        snap, draft, _, _, closing = _snapshot(request, recruiter, month)
    except LeadError as e:
        messages.error(request, str(e))
        return redirect("g_closings")
    issued = timezone.localtime(closing.closed_at).date() if closing and closing.closed_at else timezone.localdate()
    resp = HttpResponse(render_pdf(snap, issued_on=issued, draft=draft), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{_file_name(snap).replace(".pdf", "_PREVIA.pdf") if draft else _file_name(snap)}"'
    return resp


@staff_required(Role.ADMIN)
def closing_csv(request, pk, mes):
    recruiter, month = _recruiter(request, pk), _month(mes)
    try:
        snap, *_ = _snapshot(request, recruiter, month)
    except LeadError:
        raise Http404
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{_file_name(snap).replace(".pdf", ".csv")}"'
    resp.write("﻿")
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Componente", "Criador", "ID do Backstage", "Detalhe", "Valor"])
    w.writerow(["Fixo", "", "", snap.get("fraction") or "", snap["fixed"]])
    for x in snap["c1_lines"]:
        w.writerow(["Comissão 1 – 1ª LIVE", x["username"], x["tiktok_id"], f"{x['position']}º no mês", x["value"]])
    for x in snap["c2_lines"]:
        w.writerow(["Comissão 2 – Criador ativo", x["username"], x["tiktok_id"], x.get("manual") or "Qualificado no Backstage", x["value"]])
    for x in snap["c3_lines"]:
        w.writerow(["Comissão 3 – Graduação", x["username"], x["tiktok_id"], x.get("manual") or f"{x.get('diamonds')} diamantes no mês", x["value"]])
    for x in snap["adjustments"]:
        w.writerow(["Ajuste", "", "", x["label"], x["value"]])
    for x in snap["compensations"]:
        w.writerow(["Compensação", x.get("username", ""), x.get("tiktok_id", ""), x["label"], x["value"]])
    for k, label in (("gross", "Bruto"), ("inss", "INSS"), ("irrf", "IRRF"), ("iss", "ISS"), ("net", "Líquido")):
        w.writerow([label, "", "", "", snap[k]])
    return resp


# ================================================================== recrutadora
@staff_required(Role.RECRUTADORA)
def my_statements(request):
    """Os demonstrativos ficam dentro do Meu painel (etapa 5, 21/12/2026)."""
    return redirect("g_my_panel")


@staff_required(Role.RECRUTADORA)
def my_statement_pdf(request, mes):
    closing = CL.my_statement(request.user, request.agency, _month(mes))
    if closing is None:
        raise Http404
    issued = timezone.localtime(closing.closed_at).date() if closing.closed_at else timezone.localdate()
    resp = HttpResponse(render_pdf(closing.snapshot, issued_on=issued), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{_file_name(closing.snapshot)}"'
    return resp


# ================================================================== performance (etapa 4, 21/12/2026)
@staff_required(Role.ADMIN)
def performance(request):
    from crm import performance as P

    start, end = _perf_period(request)
    f = {"recrutadora": request.GET.get("recrutadora", ""), "origem": request.GET.get("origem", "")}
    data = P.build(request.agency, start, end, recruiter_id=f["recrutadora"] or None,
                   origin=f["origem"] if f["origem"] in P.ORIGIN_LABEL else None)
    return render(request, "gestao/performance.html", {"nav": "performance", "d": data, "f": f,
                                                       "all_recruiters": P.recruiters(request.agency),
                                                       "origin_choices": list(P.ORIGIN_LABEL.items())})


@staff_required(Role.ADMIN)
def performance_xlsx(request):
    from io import BytesIO

    from crm import performance as P

    start, end = _perf_period(request)
    data = P.build(request.agency, start, end, recruiter_id=request.GET.get("recrutadora") or None,
                   origin=request.GET.get("origem") if request.GET.get("origem") in P.ORIGIN_LABEL else None)
    buf = BytesIO()
    P.workbook(data).save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="Performance_recrutadoras_{start:%Y-%m-%d}_a_{end:%Y-%m-%d}.xlsx"'
    return resp


def _perf_period(request):
    """Padrão: o mês atual (do dia 1 a hoje)."""
    today = timezone.localdate()
    try:
        start = dt.date.fromisoformat(request.GET["de"]) if request.GET.get("de") else today.replace(day=1)
        end = dt.date.fromisoformat(request.GET["ate"]) if request.GET.get("ate") else today
    except ValueError:
        start, end = today.replace(day=1), today
    return (start, end) if start <= end else (end, start)


# ================================================================== Meu painel e biblioteca (etapa 5, 21/12/2026)
@staff_required(Role.RECRUTADORA)
def my_panel(request):
    from crm import my_panel as MP

    months = MP.months_for(request.user, request.agency)
    month = months[0]
    if request.GET.get("mes"):
        try:
            asked = dt.date.fromisoformat(request.GET["mes"] + "-01")
        except ValueError:
            asked = None
        month = asked if asked in months else month
    data = MP.build(request.user, request.agency, month)
    return render(request, "gestao/my_panel.html", {"nav": "my_panel", "p": data, "months": months, "labels": CL.STATE_LABEL})


@staff_required(Role.RECRUTADORA, Role.ADMIN)
def library(request):
    from crm import library as LB

    return render(request, "gestao/library.html", {"nav": "library", "items": LB.materials(request.user, request.agency),
                                                   "is_admin": Role.ADMIN in request.roles})


@staff_required(Role.RECRUTADORA, Role.ADMIN)
def library_item(request, pk):
    from crm import library as LB
    from crm.models import LibraryMaterial

    m = LibraryMaterial.objects.filter(agency=request.agency, pk=pk, archived=False).first()
    if m is None:
        raise Http404
    if Role.RECRUTADORA in request.roles:
        LB.mark_read(request.user, m)
    resp = render(request, "gestao/library_item.html", {"nav": "library", "m": m, "html": LB.render(m.body),
                                                         "is_admin": Role.ADMIN in request.roles})
    resp["X-Robots-Tag"] = "noindex, nofollow"  # confidencial: fora de buscadores
    resp["Cache-Control"] = "private, no-store"
    return resp
