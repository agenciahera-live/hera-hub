"""Convites de agência (seção 4 da especificação dos leads; pedidos da Mariana de 16/12/2026).

O convite de agência é enviado à mão no Backstage, porque o TikTok pede uma verificação de segurança. O app NÃO
guarda o código do criador: ele expira em 10 minutos e o controle fica no Backstage. O app só registra que o
convite foi enviado, para o Painel dos leads contar e para a rotina avisar o criador.

- A recrutadora marca "Convite enviado" na ficha de um lead dela (e pode desfazer o que ela marcou).
- A rotina pode avisar quais criadores pediram convite (entram "a enviar"); se mandar o código, ele é ignorado.
- As sócias veem tudo na tela Convites: marcam enviado ou recusado e desfazem.
- A rotina lê os enviados, avisa o criador no chat e confirma que avisou.

Modelo: `crm.models.LeadInvite`, um por @ do TikTok, ligado ao lead pelo @. Só as sócias e a recrutadora que
atende o lead veem (RLS em web/migrations/0029).

Decisões pequenas (16/12/2026, para a Mariana aprovar):
- Reenvio da rotina para um @ que já tem convite não muda nada (volta em "mantidos").
- O pedido pode chegar antes do lead (a Julia fala antes do WhatsApp): o convite entra mesmo sem lead.
- Toda mudança de status zera o "avisado", para a rotina avisar o criador da situação nova.
- "Desfazer" de um convite que veio da rotina volta para "a enviar"; de um que a recrutadora criou ao marcar,
  apaga o registro (ele nunca esteve na fila).
"""
import datetime as dt

from django.db import transaction
from django.utils import timezone

from .leads import LeadError, _event, _notify, _today, _url, can_edit, current, normalize_username, recruiter_name
from .models import INVITE_STATUS, Lead, LeadInvite

STATUS_LABEL = dict(INVITE_STATUS)
DONE = {"enviado", "recusado"}
MAX_PER_CALL = 2000

# Os dados fixos do convite, como lembrete na tela (especificação, seção 4).
FIXED_TERMS = [
    ("Tipo de contrato", "Regular"),
    ("Início", "No dia do envio"),
    ("Duração", "3 anos"),
    ("Idioma 1", "Português"),
    ("Benefícios adicionais", "Nenhum"),
    ("Pagamento mensal", "Nenhum"),
]

NOTICE = {
    "enviado": ("Convite enviado para {u}", "O convite de agência foi enviado no Backstage. Avise o criador para aceitar."),
    "recusado": ("Convite de {u} recusado", "O convite não pôde ser enviado. Veja com as sócias o que aconteceu."),
}


def find(agency, username):
    return LeadInvite.objects.filter(agency=agency, username__iexact=username).first()


def lead_for(invite):
    return Lead.objects.filter(agency_id=invite.agency_id, username__iexact=invite.username).first() if invite.username else None


# ================================================================== porta da rotina
def receive_from_routine(agency, payload):
    """POST /api/importacao/convites/. Roda como sistema. Devolve criados, mantidos e erros.
    O campo "codigo", se vier, é ignorado: o app não guarda o código do criador."""
    if not isinstance(payload, dict) or not isinstance(payload.get("convites"), list):
        raise LeadError("Envie {\"convites\": [...]}.")
    items = payload["convites"]
    if len(items) > MAX_PER_CALL:
        raise LeadError(f"Envie no máximo {MAX_PER_CALL} convites por vez.")
    today = _today()
    out = {"criados": [], "mantidos": [], "erros": []}
    for item in items:
        raw = item.get("usuario") if isinstance(item, dict) else None
        try:
            if not isinstance(item, dict):
                raise LeadError("Cada convite precisa ser um objeto.")
            usuario = normalize_username(item.get("usuario"))
            if not usuario:
                raise LeadError("“usuario” é obrigatório (o @ do TikTok).")
            channel = str(item.get("canal_origem") or "").strip().lower()[:30]
            received = item.get("recebido_em")
            try:
                received = dt.date.fromisoformat(str(received)[:10]) if received else today
            except ValueError:
                raise LeadError("“recebido_em” precisa ser uma data AAAA-MM-DD.")
            with transaction.atomic():
                inv = LeadInvite.objects.select_for_update().filter(agency=agency, username__iexact=usuario).first()
                if inv is None:
                    inv = LeadInvite.objects.create(agency=agency, username=usuario, channel_code=channel, received_on=received)
                    _lead_event(inv, None, "convite_recebido", "pela rotina")
                    out["criados"].append(usuario)
                else:
                    out["mantidos"].append({"usuario": usuario, "status": inv.status})
        except LeadError as e:
            out["erros"].append({"usuario": str(raw or "")[:120], "mensagem": str(e)})
    return out


def read_for_routine(agency, status=None, avisado=None):
    """GET /api/importacao/convites/?status=enviado&avisado=false."""
    qs = LeadInvite.objects.filter(agency=agency)
    if status:
        qs = qs.filter(status=status)
    if avisado is True:
        qs = qs.filter(notified_at__isnull=False)
    elif avisado is False:
        qs = qs.filter(notified_at__isnull=True)
    out = []
    for inv in qs.order_by("marked_at", "pk"):
        sent = timezone.localtime(inv.marked_at).date().isoformat() if inv.status == "enviado" and inv.marked_at else None
        out.append({"usuario": inv.username, "status": inv.status, "enviado_em": sent, "avisado": inv.notified_at is not None})
    return out


def mark_notified(agency, usernames):
    """POST /api/importacao/convites/avisado/ {"usuarios": [...]}: a rotina avisou o criador no chat."""
    if not isinstance(usernames, list):
        raise LeadError("Envie {\"usuarios\": [\"@...\"]}.")
    out = {"avisados": [], "erros": []}
    now = timezone.now()
    for raw in usernames[:MAX_PER_CALL]:
        u = normalize_username(raw if isinstance(raw, str) else "")
        inv = find(agency, u) if u else None
        if inv is None:
            out["erros"].append({"usuario": str(raw)[:120], "mensagem": "Convite não encontrado."})
        elif inv.status not in DONE:
            out["erros"].append({"usuario": u, "mensagem": "O convite ainda está “a enviar”: não há o que avisar."})
        else:
            if inv.notified_at is None:
                inv.notified_at = now
                inv.save(update_fields=["notified_at", "updated_at"])
            out["avisados"].append(u)
    return out


# ================================================================== telas
def mark_from_lead(lead, user, sent=True):
    """A recrutadora marca "Convite enviado" na ficha de um lead dela (sent=False desfaz o que ela marcou).
    Roda como ela: o RLS só deixa marcar enviado em nome dela, no lead que ela atende."""
    att = current(lead)
    if not can_edit(user, lead, att):
        raise LeadError("Só a recrutadora que atende marca o convite deste lead.")
    if not lead.username:
        raise LeadError("Primeiro registre o @ do TikTok do lead: o convite é pelo TikTok.")
    inv = find(lead.agency, lead.username)
    if sent:
        if inv is not None and inv.status == "enviado":
            return inv
        if inv is not None and inv.status == "recusado":
            raise LeadError("O convite deste lead foi marcado “recusado” pelas sócias. Fale com elas antes de enviar de novo.")
        if inv is None:
            inv = LeadInvite(agency=lead.agency, username=lead.username, channel_code=att.channel.code,
                             received_on=_today(), created_by=user)
        old = inv.status if inv.pk else None
        inv.status, inv.marked_at, inv.marked_by, inv.notified_at = "enviado", timezone.now(), user, None
        inv.save()
        _event(lead, att, "convite", user, old=STATUS_LABEL.get(old, ""), new="Enviado")
        return inv
    if inv is None or inv.status != "enviado" or inv.marked_by_id != user.pk:
        raise LeadError("Você só desfaz o convite que você mesma marcou como enviado. Se precisar, fale com as sócias.")
    _undo(inv)
    _event(lead, att, "convite", user, old="Enviado", new="desfeito")
    return None


def _undo(inv):
    """Desfazer: o que veio da rotina volta para "a enviar"; o que a recrutadora criou ao marcar é apagado."""
    if inv.created_by_id is None:
        inv.status, inv.marked_at, inv.marked_by, inv.notified_at = "a_enviar", None, None, None
        inv.save()
    else:
        inv.delete()


def mark(invite, user, status):
    """Na tela Convites (sócias): enviado, recusado, ou "a_enviar" = desfazer."""
    if status not in STATUS_LABEL:
        raise LeadError("Escolha enviado ou recusado.")
    if status == invite.status:
        return invite
    old = invite.status
    if status == "a_enviar":
        _undo(invite)
    else:
        invite.status, invite.notified_at, invite.marked_at, invite.marked_by = status, None, timezone.now(), user
        invite.save()
    lead = lead_for(invite)
    if lead is not None:
        att = current(Lead.objects.prefetch_related("attendances").get(pk=lead.pk))
        _event(lead, att, "convite", user, old=STATUS_LABEL.get(old, old), new=STATUS_LABEL[status] if status != "a_enviar" else "desfeito")
        if status in NOTICE and lead.current_recruiter_id and lead.current_recruiter_id != user.pk:
            title, body = NOTICE[status]
            _notify(lead.current_recruiter, title.format(u=invite.username), body, _url(lead))
    return invite


def _lead_event(inv, author, kind, new):
    lead = lead_for(inv)
    if lead is not None:
        att = current(Lead.objects.prefetch_related("attendances").get(pk=lead.pk))
        _event(lead, att, kind, author, new=new)


def queue(agency, days=30):
    """Para a tela: os pedidos a enviar (o mais antigo primeiro) e os tratados nos últimos dias."""
    leads = {l.username.lower(): l for l in Lead.objects.filter(agency=agency).exclude(username="").select_related("current_recruiter")}
    since = timezone.now() - dt.timedelta(days=days)
    pending = list(LeadInvite.objects.filter(agency=agency, status="a_enviar").order_by("received_on", "pk"))
    done = list(LeadInvite.objects.filter(agency=agency, status__in=DONE, marked_at__gte=since)
                .select_related("marked_by").order_by("-marked_at"))
    for inv in pending + done:
        inv.lead = leads.get(inv.username.lower())
        inv.recruiter_label = recruiter_name(inv.lead.current_recruiter) if inv.lead and inv.lead.current_recruiter else ""
    return {"pending": pending, "done": done}


def pending_count(agency):
    return LeadInvite.objects.filter(agency=agency, status="a_enviar").count()


def sent_by_username(agency):
    """{@: data do envio} dos convites enviados (para o Painel dos leads)."""
    return {u.lower(): timezone.localtime(at).date() for u, at in
            LeadInvite.objects.filter(agency=agency, status="enviado", marked_at__isnull=False).values_list("username", "marked_at")}
