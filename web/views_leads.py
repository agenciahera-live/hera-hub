"""Telas dos leads de recrutamento (16/12/2026; regras em crm/leads.py).

Quem entra: a recrutadora (Meus leads, Leads livres, Adicionar lead, detalhe dos leads dela) e as sócias (tudo, mais
correções, reabertura, painel e exportação). Gestora, analista, financeiro, conteúdo e gestora parceira não entram.
As telas rodam como o usuário logado: o RLS (web/migrations/0027) esconde o telefone e as observações de quem não
atende o lead. O que mexe no lead de outra pessoa (assumir, cadastrar conferindo @ repetido) roda como sistema
dentro do serviço, nunca aqui.
"""
import csv
import datetime as dt

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import AgencySettings, Membership, Role
from crm import invites as I
from crm import leads as L
from crm.models import LEAD_POTENTIAL, LEAD_STATUS, Lead, LeadContact, LeadEvent, LeadInvite, LeadNote
from engage.models import Notification

from .views_gestao import staff_required

LEAD_ROLES = (Role.ADMIN, Role.RECRUTADORA)
EVENT_LABEL = L.EVENT_LABEL


def _is_admin(request):
    return Role.ADMIN in request.roles


def _settings(request):
    return AgencySettings.objects.get(agency=request.agency)


def _recruiters(agency):
    return [m.user for m in Membership.objects.filter(agency=agency, role=Role.RECRUTADORA, active=True)
            .select_related("user").order_by("user__first_name", "user__email")]


def _common(request, nav):
    return {"nav": nav, "statuses": LEAD_STATUS, "potentials": LEAD_POTENTIAL, "situations": L.SITUATIONS,
            "channels": list(L.LeadChannel.objects.filter(agency=request.agency, active=True)),
            "manual_channels": L.manual_channels(request.agency), "is_admin": _is_admin(request),
            "is_recruiter": Role.RECRUTADORA in request.roles}


def _alerts(request):
    """Avisos de leads no sininho da equipe (lead novo, lead assumido): aparecem no topo de Meus leads e saem como lidos."""
    items = list(Notification.objects.filter(user=request.user, kind="lead", read_at__isnull=True)[:20])
    if items:
        Notification.objects.filter(pk__in=[n.pk for n in items]).update(read_at=timezone.now())
    return items


# ================================================================== Meus leads (e, para as sócias, todos)
@staff_required(*LEAD_ROLES)
def mine(request):
    admin = _is_admin(request)
    f = {k: request.GET.get(k, "") for k in ("status", "canal", "potencial", "situacao", "recrutadora")}
    everyone = admin and request.GET.get("ver") != "meus"
    rows = L.mine(request.user, request.agency, f, everyone=everyone)
    ctx = _common(request, "leads")
    ctx.update({"rows": rows, "f": f, "everyone": everyone, "alerts": _alerts(request),
                "recruiters": _recruiters(request.agency) if admin else [],
                "new_count": sum(1 for r in rows if r.att and r.att.status == "novo" and r.sit == L.EM_ATENDIMENTO),
                "warn_count": sum(1 for r in rows if r.warn), "st": _settings(request)})
    return render(request, "gestao/leads.html", ctx)


# ================================================================== Leads livres
@staff_required(*LEAD_ROLES)
def free(request):
    """Leads livres dos últimos 30 dias (configurável). O Arquivo (`?arquivo=1`, os mais antigos) é só das sócias."""
    archived = request.GET.get("arquivo") == "1"
    if archived and not _is_admin(request):
        raise Http404
    ctx = _common(request, "leads_free")
    ctx.update({"rows": L.free_leads(request.agency, archived=archived), "st": _settings(request), "archived": archived,
                "archived_count": len(L.free_leads(request.agency, archived=True)) if _is_admin(request) and not archived else 0})
    return render(request, "gestao/leads_free.html", ctx)


# ================================================================== Adicionar lead
FORM_FIELDS = ("usuario", "instagram", "nome", "whatsapp", "canal_origem", "conta_usada", "origem_detalhe",
               "perfil_potencial", "perfil_motivo", "observacao")


@staff_required(Role.RECRUTADORA)
def new(request):
    ctx = _common(request, "lead_new")
    data = {k: (request.POST.get(k) or "").strip() for k in FORM_FIELDS} if request.method == "POST" else {}
    ctx["d"] = data
    if request.method == "POST":
        try:
            lead, existing = L.create_manual(request.agency, request.user, data)
        except L.LeadError as e:
            ctx["error"] = str(e)
            return render(request, "gestao/lead_new.html", ctx, status=400)
        if existing is None:
            messages.success(request, f"Lead {lead.handle} cadastrado. Ele aparece em Meus leads.")
            return redirect("g_lead", lead.pk)
        ctx.update({"existing": lead, "info": existing})  # o @ já existe: não cria nem altera nada
    return render(request, "gestao/lead_new.html", ctx)


@require_POST
@staff_required(Role.RECRUTADORA)
def assume(request, pk):
    lead = Lead.objects.filter(agency=request.agency, pk=pk).first()
    if lead is None:
        raise Http404
    try:
        L.assume(lead, request.user, request.POST)
    except L.LeadError as e:
        messages.error(request, str(e))
        return redirect("g_leads_free") if request.POST.get("voltar") == "livres" else redirect("g_lead", pk)
    messages.success(request, f"Você assumiu {lead.handle}. O telefone e as observações antigas estão abaixo.")
    return redirect("g_lead", pk)


# ================================================================== Detalhe do lead
@staff_required(*LEAD_ROLES)
def detail(request, pk):
    lead = L.with_attendances(Lead.objects.filter(agency=request.agency, pk=pk)).first()
    if lead is None:
        raise Http404
    admin = _is_admin(request)
    st = _settings(request)
    L.decorate([lead], st)
    att = lead.att
    owner = L.can_edit(request.user, lead, att)
    sees_private = admin or (lead.current_recruiter_id == request.user.pk and Role.RECRUTADORA in request.roles)
    if request.method == "POST":
        a = request.POST.get("a")
        try:
            if a == "update":
                changed = L.update_attendance(lead, request.user, request.POST)
                messages.success(request, ("Salvo: " + ", ".join(changed) + ".") if changed else "Nada mudou.")
            elif a == "correct" and admin:
                changed = L.correct(lead, request.user, channel_code=request.POST.get("canal_origem") or None,
                                    recruiter_id=request.POST.get("recrutadora") or None)
                messages.success(request, ("Corrigido: " + ", ".join(changed) + ". Ficou no histórico.") if changed else "Nada mudou.")
            elif a == "profile" and admin:
                changed = L.correct(lead, request.user, profile={"potential": request.POST.get("perfil_potencial", ""),
                                                                  "reason": request.POST.get("perfil_motivo", "")})
                messages.success(request, "Análise do perfil ajustada." if changed else "Nada mudou.")
            elif a == "reopen" and admin:
                L.reopen_blocked(lead, request.user)
                messages.success(request, "Lead reaberto: está livre para qualquer recrutadora.")
            elif a == "invite":  # seção 4: a recrutadora marca que enviou o convite no Backstage (sem código)
                I.mark_from_lead(lead, request.user, sent=True)
                messages.success(request, "Convite marcado como enviado. Ele já conta no Painel dos leads.")
            elif a == "invite_undo":
                I.mark_from_lead(lead, request.user, sent=False)
                messages.success(request, "Marcação do convite desfeita.")
            else:
                raise Http404
        except L.LeadError as e:
            messages.error(request, str(e))
        return redirect("g_lead", pk)
    contact = LeadContact.objects.filter(lead=lead).first() if sees_private else None  # o RLS também esconde
    ctx = _common(request, "leads")
    ctx.update({
        "lead": lead, "att": att, "owner": owner, "sees_private": sees_private, "st": st,
        "contact": contact, "wa": L.wa_link(contact.whatsapp) if contact else "",
        "notes": list(LeadNote.objects.filter(lead=lead).select_related("author")) if sees_private else [],
        "events": [(e, EVENT_LABEL.get(e.kind, e.kind)) for e in LeadEvent.objects.filter(lead=lead).select_related("author")[:60]]
        if sees_private else [],
        "history": list(reversed(lead.attendances.all())), "info": L.describe(lead, st),
        "max_next": (timezone.localdate() + dt.timedelta(days=st.lead_next_contact_max_days)).isoformat(),
        "today": timezone.localdate().isoformat(), "recruiters": _recruiters(request.agency) if admin else [],
        "can_assume": lead.sit == L.LIVRE and Role.RECRUTADORA in request.roles and not owner
        and not (att and not att.ended_on and att.recruiter_id == request.user.pk),
        "origin_label": L.origin_label(att) if att else "", "status_label": L.STATUS_LABEL,
        # o RLS só devolve o convite para a sócia e para a recrutadora que atende (web/migrations/0029)
        "invite": I.find(request.agency, lead.username) if lead.username and sees_private else None,
        "invite_terms": I.FIXED_TERMS,
    })
    return render(request, "gestao/lead.html", ctx)


# ================================================================== Convites a enviar (seção 4)
@staff_required(Role.ADMIN)
def invites(request):
    if request.method == "POST":
        inv = LeadInvite.objects.filter(agency=request.agency, pk=request.POST.get("convite") or 0).first()
        if inv is None:
            raise Http404
        try:
            status = request.POST.get("status", "")
            I.mark(inv, request.user, status)
        except L.LeadError as e:
            messages.error(request, str(e))
        else:
            messages.success(request, f"{inv.username}: desfeito." if status == "a_enviar" else
                             f"{inv.username}: {I.STATUS_LABEL[status]}. A rotina avisa o criador no chat.")
        return redirect("g_lead_invites")
    ctx = _common(request, "lead_invites")
    ctx.update({**I.queue(request.agency), "terms": I.FIXED_TERMS})
    return render(request, "gestao/lead_invites.html", ctx)


# ================================================================== Painel das sócias
def _period(request):
    today = timezone.localdate()
    try:
        start = dt.date.fromisoformat(request.GET["de"]) if request.GET.get("de") else today - dt.timedelta(days=89)
        end = dt.date.fromisoformat(request.GET["ate"]) if request.GET.get("ate") else today
    except ValueError:
        start, end = today - dt.timedelta(days=89), today
    return (start, end) if start <= end else (end, start)


@staff_required(Role.ADMIN)
def panel(request):
    start, end = _period(request)
    ctx = _common(request, "leads_panel")
    ctx.update({"p": L.panel(request.agency, start, end), "start": start, "end": end, "st": _settings(request),
                "export_month": L.default_export_month()})
    return render(request, "gestao/leads_panel.html", ctx)


@staff_required(Role.ADMIN)
def export_xlsx(request):
    """Planilha do Excel com as abas Leads, Atendimentos e Histórico, do mês escolhido (`?mes=AAAA-MM`) ou de tudo
    (`?mes=tudo`). O arquivo vai para o computador de quem baixa; o app não guarda cópia."""
    from io import BytesIO

    mes = request.GET.get("mes") or L.default_export_month().strftime("%Y-%m")
    if mes == "tudo":
        start = end = None
        name = f"Leads_Hera_tudo_{timezone.localdate():%Y-%m-%d}.xlsx"
    else:
        try:
            start, end = L.month_bounds(mes)
        except L.LeadError:
            raise Http404
        name = f"Leads_Hera_{start:%Y-%m}.xlsx"
    buf = BytesIO()
    L.export_workbook(request.agency, start, end).save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp


@staff_required(Role.ADMIN)
def export(request):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="leads-{timezone.localdate():%Y-%m-%d}.csv"'
    resp.write("﻿")  # o Excel abre os acentos certo
    w = csv.writer(resp, delimiter=";")
    for row in L.export_rows(request.agency):
        w.writerow(row)
    return resp


# ================================================================== Recrutas do Backstage (etapa 2, 21/12/2026)
@staff_required(Role.ADMIN)
def recruits(request):
    """De quem é cada recruta (pelo e-mail de quem convidou no Backstage), as confirmações da conta principal e o que
    há para conferir. Só as sócias. Regras em crm/recruitment.py."""
    from crm import recruitment as R
    from crm.models import RecruitAttribution, RecruiterClosingLine

    if request.method == "POST":
        a = request.POST.get("a")
        try:
            if a in ("confirm", "undo"):
                att = RecruitAttribution.objects.filter(agency=request.agency, pk=request.POST.get("recruta") or 0).first()
                if att is None:
                    raise Http404
                if a == "confirm":
                    choice = request.POST.get("quem", "")
                    R.confirm(att, request.user, None if choice == "fora" else choice)
                    messages.success(request, f"{att.username or att.tiktok_id}: confirmado. Fica assim nas próximas importações.")
                else:
                    R.undo_confirm(att)
                    messages.success(request, f"{att.username or att.tiktok_id}: voltou para a regra do e-mail de quem convidou.")
            elif a == "set_id":
                line = RecruiterClosingLine.objects.filter(agency=request.agency, pk=request.POST.get("linha") or 0).first()
                if line is None:
                    raise Http404
                R.set_line_id(line, request.POST.get("creator_id"))
                messages.success(request, f"ID guardado para {line.username or 'a linha'}.")
            else:
                raise Http404
        except L.LeadError as e:
            messages.error(request, str(e))
        return redirect(f"{request.path}?mes={request.POST.get('mes', '')}")
    try:
        month = R.parse_month(request.GET["mes"]) if request.GET.get("mes") else R.default_month()
    except L.LeadError:
        month = R.default_month()
    ctx = _common(request, "recruits")
    ctx.update({"o": R.overview(request.agency, month), "recruiters": _recruiters(request.agency)})
    return render(request, "gestao/recruits.html", ctx)
