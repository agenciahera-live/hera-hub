"""Fila de convites de agência (seção 4 da especificação dos leads; pedido da Mariana de 16/12/2026).

O convite de agência é enviado à mão no Backstage, porque o TikTok pede uma verificação de segurança. A rotina só
recebe o código do criador e o manda para cá; a recrutadora também pode registrar o código de um lead dela.
Quem envia (as sócias) marca enviado, recusado ou código inválido na tela Convites a enviar. A rotina lê os que já
foram tratados, avisa o criador no chat e confirma que avisou.

Modelo: `crm.models.LeadInvite`, um por @ do TikTok, ligado ao lead pelo @. O código só aparece para as sócias e
para a recrutadora que atende o lead (RLS em web/migrations/0029); a leitura da rotina nunca o devolve.

Decisões pequenas (16/12/2026, para a Mariana aprovar):
- Reenvio com o mesmo código não muda nada. Com código novo: se ainda está "a enviar", troca o código; se estava
  "código inválido", troca o código e volta para "a enviar" (é o caso de pedir outro código ao criador); se já foi
  "enviado" ou "recusado", não muda (volta em "mantidos").
- O código pode chegar antes do lead (a Julia pede o código antes do WhatsApp): o convite entra mesmo sem lead.
- Toda mudança de status zera o "avisado", para a rotina avisar o criador da situação nova.
"""
import datetime as dt
import re

from django.db import transaction
from django.utils import timezone

from .leads import LeadError, _event, _notify, _today, _url, can_edit, current, normalize_username, recruiter_name
from .models import INVITE_STATUS, Lead, LeadInvite

STATUS_LABEL = dict(INVITE_STATUS)
DONE = {"enviado", "recusado", "codigo_invalido"}
MAX_PER_CALL = 2000
CODE_RE = re.compile(r"[A-Za-z0-9]{4,40}")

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
    "codigo_invalido": ("Código de convite inválido: {u}", "Peça ao criador um código novo e registre na tela do lead."),
}


def normalize_code(text):
    code = re.sub(r"\s", "", str(text or ""))
    if not CODE_RE.fullmatch(code):
        raise LeadError("“codigo” precisa ter de 4 a 40 letras ou números.")
    return code


def find(agency, username):
    return LeadInvite.objects.filter(agency=agency, username__iexact=username).first()


def lead_for(invite):
    return Lead.objects.filter(agency_id=invite.agency_id, username__iexact=invite.username).first() if invite.username else None


def _set_code(inv, code, channel_code=None):
    """Código novo num convite que já existe. Devolve "atualizados" ou "mantidos"."""
    if inv.code == code:
        return "mantidos"
    if inv.status == "a_enviar":
        inv.code = code
    elif inv.status == "codigo_invalido":  # o criador mandou outro código: volta para a fila
        inv.code, inv.status, inv.marked_at, inv.marked_by, inv.notified_at = code, "a_enviar", None, None, None
    else:  # já enviado ou recusado: não muda
        return "mantidos"
    if channel_code:
        inv.channel_code = channel_code
    inv.save()
    return "atualizados"


# ================================================================== porta da rotina
def receive_from_routine(agency, payload):
    """POST /api/importacao/convites/. Roda como sistema. Devolve criados, atualizados, mantidos e erros."""
    if not isinstance(payload, dict) or not isinstance(payload.get("convites"), list):
        raise LeadError("Envie {\"convites\": [...]}.")
    items = payload["convites"]
    if len(items) > MAX_PER_CALL:
        raise LeadError(f"Envie no máximo {MAX_PER_CALL} convites por vez.")
    today = _today()
    out = {"criados": [], "atualizados": [], "mantidos": [], "erros": []}
    for item in items:
        raw = item.get("usuario") if isinstance(item, dict) else None
        try:
            if not isinstance(item, dict):
                raise LeadError("Cada convite precisa ser um objeto.")
            usuario = normalize_username(item.get("usuario"))
            if not usuario:
                raise LeadError("“usuario” é obrigatório (o @ do TikTok).")
            code = normalize_code(item.get("codigo"))
            channel = str(item.get("canal_origem") or "").strip().lower()[:30]
            received = item.get("recebido_em")
            try:
                received = dt.date.fromisoformat(str(received)[:10]) if received else today
            except ValueError:
                raise LeadError("“recebido_em” precisa ser uma data AAAA-MM-DD.")
            with transaction.atomic():
                inv = LeadInvite.objects.select_for_update().filter(agency=agency, username__iexact=usuario).first()
                if inv is None:
                    inv = LeadInvite.objects.create(agency=agency, username=usuario, code=code, channel_code=channel,
                                                    received_on=received)
                    _lead_event(inv, None, "convite_recebido", "pela rotina")
                    out["criados"].append(usuario)
                    continue
                result = _set_code(inv, code, channel)
                if result == "atualizados":
                    _lead_event(inv, None, "convite_recebido", "código novo pela rotina")
                    out["atualizados"].append(usuario)
                else:
                    out["mantidos"].append({"usuario": usuario, "status": inv.status})
        except LeadError as e:
            out["erros"].append({"usuario": str(raw or "")[:120], "mensagem": str(e)})
    return out


def read_for_routine(agency, status=None, avisado=None):
    """GET /api/importacao/convites/?status=enviado&avisado=false. Nunca devolve o código."""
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
def register_from_lead(lead, user, raw_code):
    """A recrutadora registra (ou troca) o código de um lead dela, pela tela do lead. Roda como ela: o RLS só deixa
    gravar convite "a enviar" do lead que ela atende."""
    att = current(lead)
    if not can_edit(user, lead, att):
        raise LeadError("Só a recrutadora que atende registra o código deste lead.")
    if not lead.username:
        raise LeadError("Primeiro registre o @ do TikTok do lead: o convite é pelo TikTok.")
    code = normalize_code(raw_code)
    inv = find(lead.agency, lead.username)
    if inv is None:
        inv = LeadInvite.objects.create(agency=lead.agency, username=lead.username, code=code,
                                        channel_code=att.channel.code, received_on=_today(), created_by=user)
        _event(lead, att, "convite_recebido", user, new="registrado pela recrutadora")
        return inv
    if inv.status in ("enviado", "recusado"):
        raise LeadError(f"O convite deste lead já foi marcado “{STATUS_LABEL[inv.status]}” e não muda mais por aqui.")
    if _set_code(inv, code) == "atualizados":
        _event(lead, att, "convite_recebido", user, new="código novo")
    return inv


def mark(invite, user, status):
    """Na tela Convites a enviar (sócias): enviado, recusado, código inválido, ou de volta para "a enviar" (desfazer)."""
    if status not in STATUS_LABEL:
        raise LeadError("Escolha enviado, recusado ou código inválido.")
    if status == invite.status:
        return invite
    old = invite.status
    invite.status, invite.notified_at = status, None
    invite.marked_at, invite.marked_by = (timezone.now(), user) if status in DONE else (None, None)
    invite.save()
    lead = lead_for(invite)
    if lead is not None:
        att = current(Lead.objects.prefetch_related("attendances").get(pk=lead.pk))
        _event(lead, att, "convite", user, old=STATUS_LABEL.get(old, old), new=STATUS_LABEL[status])
        if status in NOTICE and lead.current_recruiter_id:
            title, body = NOTICE[status]
            _notify(lead.current_recruiter, title.format(u=invite.username), body, _url(lead))
    return invite


def _lead_event(inv, author, kind, new):
    lead = lead_for(inv)
    if lead is not None:
        att = current(Lead.objects.prefetch_related("attendances").get(pk=lead.pk))
        _event(lead, att, kind, author, new=new)


def queue(agency, days=30):
    """Para a tela: os convites a enviar (o mais antigo primeiro) e os tratados nos últimos dias."""
    leads = {l.username.lower(): l for l in Lead.objects.filter(agency=agency).exclude(username="").select_related("current_recruiter")}
    since = timezone.now() - dt.timedelta(days=days)
    pending = list(LeadInvite.objects.filter(agency=agency, status="a_enviar").select_related("created_by").order_by("received_on", "pk"))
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
