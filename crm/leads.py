"""Leads de recrutamento (pedido da Mariana de 16/12/2026; especificação "Leads de recrutamento no hera-hub", versão 3).

O hub é o lugar único dos leads: a rotina (Claude, fora do hub) envia os da conta oficial e da Julia pela porta
`/api/importacao/leads/`; cada recrutadora cadastra os que encontrou sozinha; todas registram o andamento.

Modelo (crm/models.py): um @ é um `Lead` só; cada tentativa de conversão é um `LeadAttendance` (no máximo um aberto).
O primeiro atendimento nunca é apagado e define a origem inicial. O telefone fica em `LeadContact` e as observações em
`LeadNote`: só a recrutadora que atende e as sócias leem (RLS em web/migrations/0027).

Situação do lead (prazos em Configurações da agência, `lead_*`):
- agenciado: virou criador da Hera (pela base de criadores ou marcado pela recrutadora). Nunca volta a ficar livre.
- bloqueado: status "Não elegível". Só a sócia reabre.
- em_atendimento: protegido (ver `free_on`).
- livre: o prazo venceu sem atividade, ou o lead não tem atendimento aberto. Outra recrutadora pode assumir.

Atividade = mudança de status, observação nova ou próximo contato novo, registrados pela recrutadora. O que a rotina
envia nunca conta como atividade e nunca muda status, observações, próximo passo ou próximo contato.
"""
import datetime as dt
import logging
import re

from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone

from core.models import AgencySettings, Membership, Role
from core.rls import system_context

from .models import (LEAD_POTENTIAL, LEAD_STATUS, Creator, CreatorStatus, CreatorUsername, Lead, LeadAttendance, LeadChannel,
                     LeadContact, LeadEvent, LeadNote)

logger = logging.getLogger(__name__)

EM_ATENDIMENTO, LIVRE, AGENCIADO, BLOQUEADO = "em_atendimento", "livre", "agenciado", "bloqueado"
SITUATIONS = [(EM_ATENDIMENTO, "Em atendimento"), (LIVRE, "Livre"), (AGENCIADO, "Agenciado"), (BLOQUEADO, "Bloqueado")]
SITUATION_LABEL = dict(SITUATIONS)
STATUS_LABEL = dict(LEAD_STATUS)
POTENTIAL_LABEL = dict(LEAD_POTENTIAL)
POTENTIAL_RANK = {"alto": 0, "a_conferir": 1, "baixo": 2, "": 3}
ACTIVE_STATUSES = {"primeiro_contato", "em_conversa", "sem_resposta", "live_teste_agendada", "fez_live_teste"}
CONVERSATION_STATUSES = {"em_conversa", "live_teste_agendada", "fez_live_teste", "agenciado"}
ROUTINE_ORIGIN = {"conta_oficial": "rotina", "julia": "julia"}  # canal → originado_por (a rotina só envia estes dois)
MAX_LEADS_PER_CALL = 2000
EVENT_LABEL = {
    "aberto": "Atendimento aberto", "status": "Status", "proximo_contato": "Próximo contato", "assumido": "Assumiu o lead",
    "liberado": "Atendimento liberado", "agenciado": "Agenciado(a)", "agenciado_desfeito": "Agenciado desfeito (importação desfeita)",
    "correcao_canal": "Correção do canal (sócia)", "correcao_recrutadora": "Troca de recrutadora (sócia)",
    "bloqueio_reaberto": "Bloqueio reaberto (sócia)", "perfil": "Análise do perfil ajustada (sócia)",
    "convite_recebido": "Pedido de convite", "convite": "Convite de agência",
    "dados_apagados": "Dados pessoais apagados (lead parado)",
}

# Canais padrão (a lista é configurável pelas sócias em Configurações → Canais de origem dos leads).
DEFAULT_CHANNELS = [
    # code, nome, só a rotina, pede conta, detalhe obrigatório, como pedir o detalhe
    ("conta_oficial", "Conta oficial da Hera", True, False, False, ""),
    ("julia", "Julia", True, False, False, ""),
    ("conta_recrutadora", "Conta de TikTok da recrutadora", False, True, False, ""),
    ("instagram", "Instagram", False, False, False, ""),
    ("indicacao", "Indicação", False, False, False, "Quem indicou"),
    ("outro", "Outro", False, False, True, "Qual canal"),
]


class LeadError(Exception):
    """Problema com um lead (volta em "erros" para a rotina ou como aviso na tela)."""


def ensure_channels(agency):
    """Cria os canais padrão que faltam (nunca mexe nos que as sócias mudaram)."""
    for i, (code, name, routine, account, required, label) in enumerate(DEFAULT_CHANNELS):
        LeadChannel.objects.get_or_create(agency=agency, code=code, defaults={
            "name": name, "routine_only": routine, "asks_account": account, "detail_required": required,
            "detail_label": label, "order": i})


# ================================================================== normalização
def normalize_username(text):
    """"@Exemplo " → "@exemplo". Aceita o link do perfil. Vazio ou inválido → ""."""
    t = (text or "").strip()
    m = re.search(r"(?:tiktok\.com|instagram\.com)/@?([^/?#\s]+)", t)
    if m:
        t = m.group(1)
    t = t.strip().lstrip("@").strip().lower()
    if not t or not re.fullmatch(r"[a-z0-9._]{1,60}", t):
        return ""
    return "@" + t


def normalize_phone(text):
    """Só dígitos, com DDD e sem o 55 do Brasil."""
    d = re.sub(r"\D", "", str(text or ""))
    if len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    return d[:15]


def wa_link(phone):
    return f"https://wa.me/55{phone}" if phone else ""


def _today():
    return timezone.localdate()


def _local_date(value):
    return timezone.localtime(value).date() if value else None


def _settings(agency):
    return AgencySettings.objects.get(agency=agency)


# ================================================================== situação
def current(lead):
    """O atendimento atual: o aberto, se houver (no máximo um); senão, o último. Usa a lista já carregada."""
    atts = list(lead.attendances.all())
    return next((a for a in atts if not a.ended_on), atts[-1] if atts else None)


def first(lead):
    atts = list(lead.attendances.all())
    return atts[0] if atts else None


def free_on(att, st):
    """Primeiro dia em que o atendimento aberto deixa de proteger o lead (a partir dele, o lead fica livre).

    Os prazos contam o último dia ("Novo há até 7 dias": o 7º dia depois ainda protege). Assim um atendimento aberto
    hoje fica protegido pelo menos hoje, mesmo com prazo 0."""
    last = _local_date(att.last_activity_at)
    since = att.status_since or att.started_on
    if att.status == "novo":
        until = since + dt.timedelta(days=st.lead_new_days)
        if last:
            until = max(until, last + dt.timedelta(days=st.lead_active_days))
    elif att.status == "sem_interesse":
        until = since + dt.timedelta(days=st.lead_no_interest_days)
    else:
        until = max(last or since, since) + dt.timedelta(days=st.lead_active_days)
    if att.next_contact_on:  # marcado para o futuro: protege até o dia do contato (no máximo o limite de dias)
        limit = (last or att.started_on) + dt.timedelta(days=st.lead_next_contact_max_days)
        until = max(until, min(att.next_contact_on, limit))
    return until + dt.timedelta(days=1)


def situation(lead, st, today=None, att=None):
    today = today or _today()
    att = att if att is not None else current(lead)
    if lead.agenciado_on or (att and att.end_reason == "agenciado"):
        return AGENCIADO
    if att is None or att.ended_on:
        return LIVRE
    if att.status == "nao_elegivel":
        return BLOQUEADO
    return EM_ATENDIMENTO if today < free_on(att, st) else LIVRE


def freed_since(lead, st, att=None):
    """Desde quando o lead está livre (None se não está)."""
    att = att if att is not None else current(lead)
    if att is None:
        return _local_date(lead.created_at)
    if att.ended_on:
        return att.ended_on
    return free_on(att, st)


def idle_days(att, today=None):
    """Há quantos dias o atendimento está parado (sem atividade da recrutadora)."""
    today = today or _today()
    last = _local_date(att.last_activity_at) or att.started_on
    return max((today - last).days, 0)


def days_left(att, st, today=None):
    """Quantos dias faltam para o lead ficar livre (só para atendimento aberto e protegido)."""
    today = today or _today()
    return (free_on(att, st) - today).days


def with_attendances(qs):
    return qs.prefetch_related(Prefetch("attendances", queryset=LeadAttendance.objects.select_related(
        "channel", "recruiter", "originated_by").order_by("pk")))


# ================================================================== recrutadoras
def recruiters(agency, active_only=True):
    """{identificador: usuário} das recrutadoras da agência."""
    qs = Membership.objects.filter(agency=agency, role=Role.RECRUTADORA).exclude(lead_code="").select_related("user")
    if active_only:
        qs = qs.filter(active=True)
    return {m.lead_code.lower(): m.user for m in qs.order_by("-active", "pk")}


def recruiter_codes(agency):
    """{user_id: identificador} (inclusive de quem já não está ativa), para a leitura de volta."""
    out = {}
    for m in Membership.objects.filter(agency=agency, role=Role.RECRUTADORA).exclude(lead_code="").order_by("active", "pk"):
        out[m.user_id] = m.lead_code.lower()
    return out


def is_recruiter(user, agency):
    return Membership.objects.filter(user=user, agency=agency, role=Role.RECRUTADORA, active=True).exists()


def recruiter_name(user):
    if user is None:
        return "—"
    return user.get_full_name() or user.first_name or user.email or user.username


def origin_label(att):
    if att.origin == "recrutadora":
        return recruiter_name(att.originated_by)
    return dict(LeadAttendance.ORIGIN).get(att.origin, att.origin)


# ================================================================== registro de histórico e avisos
def _event(lead, att, kind, author=None, old="", new=""):
    LeadEvent.objects.create(agency_id=lead.agency_id, lead=lead, attendance=att, kind=kind, author=author,
                             old=str(old or "")[:200], new=str(new or "")[:200])


def _notify(user, title, body, url):
    from engage.services import notify

    if user is not None:
        notify(user=user, kind="lead", title=title[:160], body=body[:500], url=url)


def _url(lead):
    return f"/gestao/leads/{lead.pk}/"


def _open(lead, channel, recruiter, origin, *, originated_by=None, opened_as="novo", today=None, **fields):
    today = today or _today()
    att = LeadAttendance.objects.create(
        agency_id=lead.agency_id, lead=lead, channel=channel, recruiter=recruiter, origin=origin, originated_by=originated_by,
        opened_as=opened_as, started_on=today, status="novo", status_since=today, **fields)
    if lead.current_recruiter_id != recruiter.pk:
        lead.current_recruiter = recruiter
        lead.save(update_fields=["current_recruiter", "updated_at"])
    _event(lead, att, "aberto", originated_by if origin == "recrutadora" else None, new=f"{channel.code} · {recruiter_name(recruiter)}")
    return att


def _release(lead, att, st, by=None, today=None):
    """Encerra o atendimento parado como "liberado" (outra pessoa assumiu)."""
    if att is None or att.ended_on:
        return
    today = today or _today()
    att.freed_on = min(free_on(att, st), today)
    att.ended_on, att.end_reason = today, "liberado"
    att.save(update_fields=["freed_on", "ended_on", "end_reason", "updated_at"])
    _event(lead, att, "liberado", by)


# ================================================================== 1. entrada pela rotina
def _bool_or_none(item, key):
    if key not in item:
        return False, None
    v = item[key]
    if v is None or isinstance(v, bool):
        return True, v
    raise LeadError(f"“{key}” precisa ser true, false ou null.")


def _date_or_none(item, key):
    v = item.get(key)
    if v in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        raise LeadError(f"“{key}” precisa ser uma data AAAA-MM-DD.")


def _text(item, key, limit):
    v = item.get(key)
    return None if v is None else str(v).strip()[:limit]


def _profile_fields(item, today):
    """Campos da análise de perfil enviados pela rotina (só os que vieram)."""
    out = {}
    if "perfil_potencial" in item:
        p = (item.get("perfil_potencial") or "").strip().lower()
        if p and p not in POTENTIAL_LABEL:
            raise LeadError("“perfil_potencial” precisa ser alto, a_conferir ou baixo.")
        out["potential"] = p
    if "perfil_motivo" in item:
        out["potential_reason"] = _text(item, "perfil_motivo", 300) or ""
    if "nicho" in item:
        out["niche"] = _text(item, "nicho", 120) or ""
    if "seguidores" in item:
        v = item.get("seguidores")
        if v in (None, ""):
            out["followers"] = None
        else:
            try:
                out["followers"] = max(int(v), 0)
            except (TypeError, ValueError):
                raise LeadError("“seguidores” precisa ser um número.")
    has, v = _bool_or_none(item, "ja_faz_live")
    if has:
        out["does_live"] = v
    if out:
        out["profile_analyzed_on"] = _date_or_none(item, "perfil_analisado_em") or today
    return out


def _routine_fields(item):
    """Dados da rotina que ficam no atendimento (resumo, qualificação, melhor horário, data do lead)."""
    out = {}
    for key, field, limit in (("resumo_conversa", "summary", 5000), ("qualificacao", "qualification", 2000),
                              ("melhor_horario_contato", "best_time", 120)):
        if key in item:
            out[field] = _text(item, key, limit) or ""
    has, v = _bool_or_none(item, "qualificado")
    if has:
        out["qualified"] = v
    if "lead_em" in item:
        out["lead_on"] = _date_or_none(item, "lead_em")
    return out


def _lead_fields(item):
    out = {}
    if "nome" in item:
        out["name"] = _text(item, "nome", 160) or ""
    if "link" in item:
        link = _text(item, "link", 300) or ""
        if link and not link.startswith(("http://", "https://")):
            raise LeadError("“link” precisa começar com https://")
        out["link"] = link
    return out


def _save(obj, fields):
    changed = [k for k, v in fields.items() if getattr(obj, k) != v]
    for k in changed:
        setattr(obj, k, fields[k])
    if changed:
        obj.save(update_fields=changed + (["updated_at"] if hasattr(obj, "updated_at") else []))
    return changed


def _set_phone(lead, phone):
    if phone is None:
        return
    c, _ = LeadContact.objects.get_or_create(lead=lead, defaults={"agency_id": lead.agency_id})
    if phone and c.whatsapp != phone:
        c.whatsapp = phone
        c.save(update_fields=["whatsapp", "updated_at"])


def find_lead(agency, username="", instagram=""):
    qs = with_attendances(Lead.objects.filter(agency=agency))
    if username:
        lead = qs.filter(username__iexact=username).first()
        if lead:
            return lead
    if instagram:
        return qs.filter(instagram__iexact=instagram).first()
    return None


def hera_creator(agency, username):
    """Criador da Hera (que não saiu) com este @, atual ou antigo."""
    u = username.lstrip("@")
    if not u:
        return None
    alive = Creator.objects.filter(agency=agency).exclude(status__in=[CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO])
    c = alive.filter(username__iexact=u).first()
    if c:
        return c
    old = CreatorUsername.objects.filter(creator__in=alive, username__iexact=u).select_related("creator").first()
    return old.creator if old else None


def _joined(creator):
    return _local_date(creator.joined_at) if creator.joined_at else None


def receive_from_routine(agency, payload):
    """POST /api/importacao/leads/ (seção 1). Roda como sistema (a chave vale pela agência inteira).

    Devolve {"criados", "atualizados", "reabertos", "origem_mantida", "erros"}. Um lead com erro não impede os outros.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("leads"), list):
        raise LeadError("Envie {\"leads\": [...]}.")
    items = payload["leads"]
    if len(items) > MAX_LEADS_PER_CALL:
        raise LeadError(f"Envie no máximo {MAX_LEADS_PER_CALL} leads por vez.")
    st, today = _settings(agency), _today()
    recs, codes = recruiters(agency), recruiter_codes(agency)
    channels = {c.code: c for c in LeadChannel.objects.filter(agency=agency, active=True)}
    out = {"criados": [], "atualizados": [], "reabertos": [], "origem_mantida": [], "erros": []}
    new_for = {}
    for item in items:
        raw = item.get("usuario") if isinstance(item, dict) else None
        try:
            with transaction.atomic():
                if not isinstance(item, dict):
                    raise LeadError("Cada lead precisa ser um objeto JSON.")
                bucket, info = _receive_one(agency, item, st, today, recs, codes, channels)
        except LeadError as e:
            out["erros"].append({"usuario": str(raw or ""), "mensagem": str(e)})
            continue
        except Exception:  # erro inesperado num lead não impede os outros; o log não leva os dados do lead
            logger.exception("Leads da rotina: erro inesperado num lead")
            out["erros"].append({"usuario": str(raw or ""), "mensagem": "Erro interno com este lead. Nada dele foi gravado."})
            continue
        if bucket == "origem_mantida":
            out[bucket].append(info)
        else:
            out[bucket].append(info["usuario"])
            if bucket in ("criados", "reabertos"):
                new_for.setdefault(info["recruiter"], []).append(info)
    for user, infos in new_for.items():  # aviso de lead novo (sininho da equipe; contador em Meus leads)
        n = len(infos)
        names = ", ".join(i["usuario"] for i in infos[:5]) + ("…" if n > 5 else "")
        _notify(user, f"{n} lead{'s' if n > 1 else ''} novo{'s' if n > 1 else ''} para você", names, "/gestao/leads/")
    return out


def _receive_one(agency, item, st, today, recs, codes, channels):
    usuario = normalize_username(item.get("usuario"))
    if not usuario:
        raise LeadError("“usuario” é obrigatório (o @ do TikTok).")
    code = str(item.get("canal_origem") or "").strip().lower()
    if code not in ROUTINE_ORIGIN:
        raise LeadError("A rotina só envia “canal_origem” conta_oficial ou julia.")
    channel = channels.get(code)
    if channel is None:
        raise LeadError(f"O canal {code} está desligado em Configurações.")
    rcode = str(item.get("recrutadora") or "").strip().lower()
    recruiter = recs.get(rcode)
    if recruiter is None:
        raise LeadError(f"Recrutadora “{rcode}” não existe no hub (Configurações → Papéis → identificador nos leads).")
    phone = normalize_phone(item["whatsapp"]) if item.get("whatsapp") else None
    profile, routine, lead_data = _profile_fields(item, today), _routine_fields(item), _lead_fields(item)

    lead = find_lead(agency, usuario)
    if lead is None:
        creator = hera_creator(agency, usuario)
        joined = _joined(creator) if creator else None
        lead_on = routine.get("lead_on") or today
        if creator and (joined is None or joined < lead_on):
            raise LeadError(f"{usuario} já é criador da Hera" + (f" desde {joined:%d/%m/%Y}." if joined else "."))
        lead = Lead.objects.create(agency=agency, username=usuario, **lead_data, **profile)
        att = _open(lead, channel, recruiter, ROUTINE_ORIGIN[code], today=today, **routine)
        _set_phone(lead, phone or "")
        if creator:  # entrou na Hera depois do contato da rotina (leads antigos reenviados): já é conversão
            mark_agenciado(lead, joined, creator=creator, confirmed=True, today=today)
        return "criados", {"usuario": usuario, "recruiter": recruiter}

    att = current(lead)
    sit = situation(lead, st, today, att)
    same = att is not None and att.channel.code == code and att.recruiter_id == recruiter.pk
    if sit == LIVRE:  # voltou a responder pela rotina: abre um atendimento novo com o canal e a recrutadora enviados
        before = att.recruiter if att else None
        _release(lead, att, st, today=today)
        _save(lead, {**lead_data, **profile})
        _open(lead, channel, recruiter, ROUTINE_ORIGIN[code], opened_as="reaberto", today=today, **routine)
        _set_phone(lead, phone)
        if before is not None and before.pk != recruiter.pk:
            _notify(before, f"{usuario} voltou pela rotina e foi para {recruiter_name(recruiter)}",
                    "O lead estava parado e ficou livre. As observações continuam no lead.", _url(lead))
        return "reabertos", {"usuario": usuario, "recruiter": recruiter}
    if sit == EM_ATENDIMENTO and same:
        _save(lead, {**lead_data, **profile})
        _save(att, routine)
        _set_phone(lead, phone)
        return "atualizados", {"usuario": usuario}
    # em atendimento com outro canal ou outra recrutadora, agenciado ou bloqueado: só a análise de perfil muda
    _save(lead, profile)
    return "origem_mantida", {"usuario": usuario, "canal_origem": att.channel.code if att else None,
                              "recrutadora": codes.get(att.recruiter_id, "") if att else None, "situacao": sit}


# ================================================================== 3. leitura de volta para a rotina
def _iso(value):
    return timezone.localtime(value).replace(microsecond=0).isoformat() if value else None


def updated_at(lead, st, att, sit):
    stamps = [lead.updated_at] + [a.updated_at for a in lead.attendances.all()]
    if sit == LIVRE and att is not None and not att.ended_on:  # ficou livre sozinho, pelo prazo: a situação mudou nesse dia
        day = free_on(att, st)
        stamps.append(timezone.make_aware(dt.datetime.combine(day, dt.time())))
    return max(s for s in stamps if s)


def read_for_routine(agency, desde=None, canal=None, situacao=None):
    """GET /api/importacao/leads/ (seção 3): em que pé está cada lead. Sem telefone e sem observações."""
    st, today, codes = _settings(agency), _today(), recruiter_codes(agency)
    out = []
    for lead in with_attendances(Lead.objects.filter(agency=agency).exclude(username="")).order_by("pk"):
        att, ini = current(lead), first(lead)
        sit = situation(lead, st, today, att)
        stamp = updated_at(lead, st, att, sit)
        if desde and _local_date(stamp) < desde:
            continue
        if canal and (att is None or att.channel.code != canal):
            continue
        if situacao and sit != situacao:
            continue
        out.append({
            "usuario": lead.username, "situacao": sit,
            "canal_origem": att.channel.code if att else None,
            "originado_por": _origin_code(att, codes) if att else None,
            "recrutadora": codes.get(att.recruiter_id, "") if att else None,
            "status": att.status if att else None,
            "proximo_contato_em": att.next_contact_on.isoformat() if att and att.next_contact_on else None,
            "origem_inicial": {"canal_origem": ini.channel.code, "originado_por": _origin_code(ini, codes),
                               "iniciado_em": ini.started_on.isoformat()} if ini else None,
            "atendimentos": len(lead.attendances.all()),
            "perfil_potencial": lead.potential or None,
            "agenciado_em": lead.agenciado_on.isoformat() if lead.agenciado_on else None,
            "atualizado_em": _iso(stamp),
        })
    return out


def _origin_code(att, codes):
    if att.origin == "recrutadora":
        return codes.get(att.originated_by_id, "recrutadora")
    return att.origin


# ================================================================== 2. telas: cadastro manual e assumir
def manual_channels(agency):
    return list(LeadChannel.objects.filter(agency=agency, active=True, routine_only=False))


def _check_channel(agency, code, account, detail):
    channel = LeadChannel.objects.filter(agency=agency, active=True, routine_only=False, code=code).first()
    if channel is None:
        raise LeadError("Escolha o canal de origem. Conta oficial e Julia são só da rotina.")
    if channel.asks_account and not account:
        raise LeadError("Diga qual conta de TikTok você usou.")
    if channel.detail_required and not detail:
        raise LeadError(f"Preencha “{channel.detail_label or 'detalhe da origem'}”.")
    return channel


def describe(lead, st, today=None):
    """Frase de quem atende, para quando alguém tenta registrar um @ que já existe."""
    today = today or _today()
    att = current(lead)
    sit = situation(lead, st, today, att)
    if att is None:
        return {"situacao": sit, "texto": "Lead sem atendimento: está livre."}
    who, canal, status = recruiter_name(att.recruiter), att.channel.name, STATUS_LABEL.get(att.status, att.status)
    if sit == LIVRE:
        text = (f"Já foi lead de {who}, canal {canal}, último status “{status}”, parado há {idle_days(att, today)} "
                f"dia{'s' if idle_days(att, today) != 1 else ''}. Está livre: você pode assumir.")
    elif sit == AGENCIADO:
        text = f"Já é agenciado(a) desde {lead.agenciado_on:%d/%m/%Y}, pelo atendimento de {who} (canal {canal})." if lead.agenciado_on \
            else f"Já é agenciado(a), pelo atendimento de {who} (canal {canal})."
    elif sit == BLOQUEADO:
        text = f"Bloqueado: {who} marcou como não elegível em {att.status_since:%d/%m/%Y}. Só uma sócia reabre."
    else:
        text = f"Em atendimento por {who}, canal {canal}, desde {att.started_on:%d/%m/%Y}. Status: {status}."
    return {"situacao": sit, "texto": text, "recrutadora": who, "canal": canal, "desde": att.started_on, "status": status}


def create_manual(agency, user, data):
    """Cadastro manual pela recrutadora ("Adicionar lead"). Devolve (lead, None) ou (lead existente, descrição) quando o
    @ já existe (o hub não cria nem altera nada). Roda como sistema: confere @ repetido em toda a agência e na base de
    criadores, que a recrutadora não lê inteira."""
    if not is_recruiter(user, agency):
        raise LeadError("Só uma recrutadora cadastra lead.")
    username = normalize_username(data.get("usuario"))
    instagram = normalize_username(data.get("instagram"))
    if data.get("usuario") and not username:
        raise LeadError("O @ do TikTok tem letras, números, ponto ou sublinhado.")
    if not username and not instagram:
        raise LeadError("Informe o @ do TikTok (ou, se ainda não tiver TikTok, o @ do Instagram).")
    account, detail = (data.get("conta_usada") or "").strip()[:120], (data.get("origem_detalhe") or "").strip()[:200]
    potential = (data.get("perfil_potencial") or "").strip()
    if potential and potential not in POTENTIAL_LABEL:
        raise LeadError("Potencial inválido.")
    with system_context():
        channel = _check_channel(agency, data.get("canal_origem"), account, detail)
        st = _settings(agency)
        existing = find_lead(agency, username, instagram)
        if existing is not None:
            return existing, describe(existing, st)
        creator = hera_creator(agency, username) if username else None
        if creator:
            raise LeadError(f"{username} já é criador da Hera.")
        with transaction.atomic():
            lead = Lead.objects.create(
                agency=agency, username=username, instagram=instagram, name=(data.get("nome") or "").strip()[:160],
                link=f"https://www.tiktok.com/{username}" if username else "", potential=potential,
                potential_reason=(data.get("perfil_motivo") or "").strip()[:300],
                profile_analyzed_on=_today() if potential else None, created_by=user)
            att = _open(lead, channel, user, "recrutadora", originated_by=user, account_used=account, origin_detail=detail)
            _set_phone(lead, normalize_phone(data.get("whatsapp")))
            note = (data.get("observacao") or "").strip()
            if note:
                LeadNote.objects.create(agency=agency, lead=lead, attendance=att, author=user, body=note[:4000])
                att.last_activity_at = timezone.now()
                att.save(update_fields=["last_activity_at", "updated_at"])
        return lead, None


def assume(lead, user, data):
    """"Assumir lead": só lead livre. Encerra o atendimento parado como "liberado", abre um novo com o canal e a
    recrutadora de quem assumiu e avisa a anterior. As observações antigas continuam visíveis (são do lead)."""
    agency = lead.agency
    if not is_recruiter(user, agency):
        raise LeadError("Só uma recrutadora assume lead.")
    account, detail = (data.get("conta_usada") or "").strip()[:120], (data.get("origem_detalhe") or "").strip()[:200]
    with system_context(), transaction.atomic():
        Lead.objects.select_for_update().filter(pk=lead.pk).first()  # duas recrutadoras ao mesmo tempo: uma espera a outra
        lead = with_attendances(Lead.objects.filter(pk=lead.pk)).get()
        channel = _check_channel(agency, data.get("canal_origem"), account, detail)
        st = _settings(agency)
        att = current(lead)
        sit = situation(lead, st, att=att)
        if sit != LIVRE:
            raise LeadError(describe(lead, st)["texto"])
        if att and not att.ended_on and att.recruiter_id == user.pk:
            raise LeadError("Este lead é seu: registre uma atividade (status, observação ou próximo contato) para retomar.")
        before = att.recruiter if att else None
        _release(lead, att, st, by=user)
        new = _open(lead, channel, user, "recrutadora", originated_by=user, opened_as="assumido",
                    account_used=account, origin_detail=detail)
        _event(lead, new, "assumido", user, old=recruiter_name(before) if before else "", new=recruiter_name(user))
        if before is not None:
            _notify(before, f"{lead.handle} foi assumido por {recruiter_name(user)}",
                    "O lead estava parado e ficou livre. Ele agora aparece só para quem assumiu.", "/gestao/leads/")
        return new


# ================================================================== 2. telas: o que a recrutadora edita
def can_edit(user, lead, att):
    return att is not None and not att.ended_on and att.recruiter_id == user.pk and lead.current_recruiter_id == user.pk


def update_attendance(lead, user, data, today=None):
    """Status, próximo passo, próximo contato e observação nova, pela recrutadora que atende. Roda como ela (o RLS só
    deixa gravar o atendimento dela). Devolve a lista do que mudou."""
    today = today or _today()
    att = current(lead)
    if not can_edit(user, lead, att):
        raise LeadError("Só a recrutadora que atende muda este lead.")
    st = _settings(lead.agency)
    changed, activity = [], False
    status = data.get("status")
    if status and status != att.status:
        if status not in STATUS_LABEL:
            raise LeadError("Status inválido.")
        _event(lead, att, "status", user, old=att.status, new=status)
        if att.status == "novo" and att.first_contact_at is None:  # primeiro contato: a 1ª saída de "Novo"
            att.first_contact_at = timezone.now()
        att.status, att.status_since = status, today
        if status in CONVERSATION_STATUSES:
            att.reached_conversation = True
        changed.append("status")
        activity = True
    if "proximo_passo" in data:
        step = (data.get("proximo_passo") or "").strip()[:300]
        if step != att.next_step:
            att.next_step = step
            changed.append("próximo passo")
    if "proximo_contato_em" in data:
        raw = (data.get("proximo_contato_em") or "").strip()
        try:
            day = dt.date.fromisoformat(raw) if raw else None
        except ValueError:
            raise LeadError("Data do próximo contato inválida.")
        if day and (day < today or day > today + dt.timedelta(days=st.lead_next_contact_max_days)):
            raise LeadError(f"O próximo contato vai de hoje até {st.lead_next_contact_max_days} dias à frente.")
        if day != att.next_contact_on:
            _event(lead, att, "proximo_contato", user, old=att.next_contact_on or "", new=day or "")
            att.next_contact_on = day
            changed.append("próximo contato")
            activity = activity or day is not None
    note = (data.get("observacao") or "").strip()
    if note:
        LeadNote.objects.create(agency_id=lead.agency_id, lead=lead, attendance=att, author=user, body=note[:4000])
        changed.append("observação")
        activity = True
    if not changed:
        return []
    if activity:
        att.last_activity_at = timezone.now()
    if att.status == "agenciado":
        att.save()
        mark_agenciado(lead, today, by=user)
        return changed
    att.save()
    return changed


def mark_agenciado(lead, day, creator=None, confirmed=False, by=None, today=None):
    """O lead virou criador da Hera. A conversão conta para o atendimento ativo (o último). Roda como sistema."""
    with system_context():
        lead = with_attendances(Lead.objects.filter(pk=lead.pk)).get()
        att = current(lead)
        day = day or today or _today()
        if att is not None:
            if att.status != "agenciado":
                _event(lead, att, "status", by, old=att.status, new="agenciado")
            att.status, att.reached_conversation = "agenciado", True
            att.status_since = att.status_since if att.ended_on else day
            if not att.ended_on or att.end_reason != "agenciado":
                att.ended_on, att.end_reason = max(day, att.started_on), "agenciado"
            if confirmed:
                att.agenciado_confirmed = True
            att.save()
        fields = {"agenciado_on": lead.agenciado_on or day}
        if creator is not None:
            fields["creator"] = creator
        _save(lead, fields)
        _event(lead, att, "agenciado", by, new=("confirmado pela base de criadores" if confirmed else "marcado pela recrutadora"))
    return lead


# ================================================================== ligação com a base de criadores
def link_creators(agency, creator_ids):
    """Importação do Backstage: o @ de um lead que aparece como criador da Hera marca o lead como agenciado, com a data
    de entrada do criador (ou a de hoje, se ela for anterior ao primeiro contato). Roda como sistema. Devolve quantos."""
    if not creator_ids:
        return 0
    with system_context():
        open_leads = {l.username.lstrip("@"): l for l in with_attendances(
            Lead.objects.filter(agency=agency).exclude(username=""))
            if not (l.agenciado_on and l.creator_id)}
        if not open_leads:
            return 0
        n = 0
        creators = (Creator.objects.filter(pk__in=creator_ids)
                    .exclude(status__in=[CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO]).prefetch_related("usernames"))
        for c in creators:
            names = {c.username.lower()} | {u.username.lower() for u in c.usernames.all()}
            lead = next((open_leads[n_] for n_ in names if n_ in open_leads), None)
            if lead is None:
                continue
            if lead.agenciado_on:  # a recrutadora já tinha marcado: agora a base de criadores confirma
                mark_agenciado(lead, lead.agenciado_on, creator=c, confirmed=True)
                n += 1
                continue
            ini = first(lead)
            joined = _joined(c)
            day = joined if joined and ini and joined >= ini.started_on else _today()
            mark_agenciado(lead, day, creator=c, confirmed=True)
            n += 1
        return n


def unlink_creator(creator_id):
    """"Desfazer" de uma importação que tinha criado o criador: o lead volta a como estava antes da ligação, se foi a
    base de criadores que marcou o agenciado (o que a recrutadora marcou fica)."""
    with system_context():
        for lead in with_attendances(Lead.objects.filter(creator_id=creator_id)):
            att = current(lead)
            marked = LeadEvent.objects.filter(attendance=att, kind="status", new="agenciado").order_by("-at", "-pk").first() \
                if att is not None else None
            auto = att is not None and att.agenciado_confirmed and marked is not None and marked.author_id is None
            if auto:
                att.agenciado_confirmed = False
                att.status, att.ended_on, att.end_reason = marked.old or "novo", None, ""
                att.save()
                _save(lead, {"agenciado_on": None, "creator": None})
                _event(lead, att, "agenciado_desfeito", None)
            else:
                if att is not None and att.agenciado_confirmed:
                    att.agenciado_confirmed = False
                    att.save(update_fields=["agenciado_confirmed", "updated_at"])
                _save(lead, {"creator": None})


# ================================================================== sócias: correções e reabertura
def correct(lead, admin, channel_code=None, recruiter_id=None, profile=None):
    """Só a sócia corrige canal ou recrutadora do atendimento atual; cada correção fica no histórico."""
    agency = lead.agency
    att = current(lead)
    if att is None:
        raise LeadError("Lead sem atendimento.")
    changed = []
    if channel_code and channel_code != att.channel.code:
        ch = LeadChannel.objects.filter(agency=agency, code=channel_code).first()
        if ch is None:
            raise LeadError("Canal inválido.")
        _event(lead, att, "correcao_canal", admin, old=att.channel.code, new=ch.code)
        att.channel = ch
        if ch.code in ROUTINE_ORIGIN:
            att.origin, att.originated_by = ROUTINE_ORIGIN[ch.code], None
        elif att.origin != "recrutadora":
            att.origin, att.originated_by = "recrutadora", att.recruiter
        changed.append("canal")
    if recruiter_id and int(recruiter_id) != att.recruiter_id:
        m = Membership.objects.filter(agency=agency, role=Role.RECRUTADORA, active=True, user_id=recruiter_id).select_related("user").first()
        if m is None:
            raise LeadError("Escolha uma recrutadora ativa.")
        before = att.recruiter
        _event(lead, att, "correcao_recrutadora", admin, old=recruiter_name(before), new=recruiter_name(m.user))
        att.recruiter = m.user
        if att.origin == "recrutadora" and att.originated_by_id == before.pk and att.opened_as != "assumido":
            att.originated_by = m.user
        changed.append("recrutadora")
        if not att.ended_on or att.end_reason == "agenciado":
            lead.current_recruiter = m.user
            lead.save(update_fields=["current_recruiter", "updated_at"])
        _notify(m.user, f"{lead.handle} agora é seu", "Uma sócia passou este lead para você.", _url(lead))
    if changed:
        att.save()
    if profile is not None:
        p = profile.get("potential", lead.potential)
        if p and p not in POTENTIAL_LABEL:
            raise LeadError("Potencial inválido.")
        fields = {"potential": p or "", "potential_reason": (profile.get("reason", lead.potential_reason) or "")[:300]}
        if _save(lead, fields):
            _event(lead, att, "perfil", admin, new=f"{fields['potential']} · {fields['potential_reason']}"[:200])
            changed.append("perfil")
    return changed


def reopen_blocked(lead, admin):
    """A sócia reabre um lead bloqueado (não elegível): o atendimento é encerrado e o lead fica livre."""
    st = _settings(lead.agency)
    att = current(lead)
    if situation(lead, st, att=att) != BLOQUEADO:
        raise LeadError("Só lead bloqueado é reaberto.")
    att.ended_on, att.end_reason, att.freed_on = _today(), "encerrado", _today()
    att.save()
    _event(lead, att, "bloqueio_reaberto", admin)
    _notify(att.recruiter, f"{lead.handle} foi reaberto por uma sócia", "O lead ficou livre para qualquer recrutadora.", "/gestao/leads/livres/")


# ================================================================== listas das telas
def decorate(leads, st, today=None):
    """Prepara cada lead para a tela: atendimento atual, situação, dias parado e dias para ficar livre."""
    today = today or _today()
    for lead in leads:
        lead.att = current(lead)
        lead.first_att = first(lead)
        lead.sit = situation(lead, st, today, lead.att)
        lead.sit_label = SITUATION_LABEL[lead.sit]
        lead.idle = idle_days(lead.att, today) if lead.att else None
        lead.left = days_left(lead.att, st, today) if lead.att and lead.sit == EM_ATENDIMENTO else None
        lead.warn = lead.left is not None and 0 < lead.left <= st.lead_warn_days and lead.att.status != "sem_interesse"
        nc = lead.att.next_contact_on if lead.att else None
        lead.due = bool(nc and nc <= today and lead.sit == EM_ATENDIMENTO)
        lead.overdue = bool(nc and nc < today)
        lead.freed = freed_since(lead, st, lead.att) if lead.sit == LIVRE else None
        lead.archived = is_archived(lead, st, today)
    return leads


def is_archived(lead, st, today=None):
    """Lead livre há mais de `lead_free_visible_days` (30): sai das listas das recrutadoras e vai para o Arquivo das
    sócias (decisão de 21/12/2026). Não muda nada no lead: o @ continua conferido e a rotina ainda pode reabrir."""
    today = today or _today()
    att = lead.att if hasattr(lead, "att") else current(lead)
    sit = lead.sit if hasattr(lead, "sit") else situation(lead, st, today, att)
    if sit != LIVRE:
        return False
    since = freed_since(lead, st, att)
    return bool(since and (today - since).days > st.lead_free_visible_days)


def mine(user, agency, filters=None, everyone=False):
    """Meus leads: os que a recrutadora atende (atendimento aberto ou que virou agenciado). As sócias veem todos."""
    st = _settings(agency)
    qs = Lead.objects.filter(agency=agency)
    if not everyone:
        qs = qs.filter(current_recruiter=user)
    leads = decorate(list(with_attendances(qs)), st)
    if not everyone:  # o parado há mais de 30 dias sai também da lista dela (vai para o Arquivo das sócias)
        leads = [l for l in leads if l.att and l.att.recruiter_id == user.pk and (not l.att.ended_on or l.att.end_reason == "agenciado")
                 and not l.archived]
    f = filters or {}
    if f.get("status"):
        leads = [l for l in leads if l.att and l.att.status == f["status"]]
    if f.get("canal"):
        leads = [l for l in leads if l.att and l.att.channel.code == f["canal"]]
    if f.get("potencial"):
        leads = [l for l in leads if (l.potential or "sem") == f["potencial"]]
    if f.get("situacao"):
        leads = [l for l in leads if l.sit == f["situacao"]]
    if f.get("recrutadora"):
        leads = [l for l in leads if l.att and str(l.att.recruiter_id) == str(f["recrutadora"])]
    closed = {AGENCIADO: 2, BLOQUEADO: 2}

    def key(l):
        first_ = 0 if l.att and (l.att.status == "novo" or l.due) and l.sit == EM_ATENDIMENTO else 1
        return (closed.get(l.sit, first_), POTENTIAL_RANK.get(l.potential, 3),
                l.att.next_contact_on or dt.date.max if l.att else dt.date.max, -l.pk)

    return sorted(leads, key=key)


def free_leads(agency, archived=False, today=None):
    """Leads livres: comum a todas as recrutadoras, potencial alto primeiro. Sem telefone. Só os que ficaram livres nos
    últimos `lead_free_visible_days`; com `archived=True`, os mais antigos (Arquivo, só sócias)."""
    st = _settings(agency)
    leads = [l for l in decorate(list(with_attendances(Lead.objects.filter(agency=agency))), st, today)
             if l.sit == LIVRE and l.archived == archived]
    if archived:
        return sorted(leads, key=lambda l: (l.freed or dt.date.min), reverse=True)
    return sorted(leads, key=lambda l: (POTENTIAL_RANK.get(l.potential, 3), -(l.idle or 0), l.pk))


def new_count(user, agency):
    """Contador de leads novos da recrutadora (status Novo, ainda protegido)."""
    st = _settings(agency)
    qs = with_attendances(Lead.objects.filter(agency=agency, current_recruiter=user))
    return sum(1 for l in qs if (a := current(l)) and not a.ended_on and a.recruiter_id == user.pk and a.status == "novo"
               and situation(l, st, att=a) == EM_ATENDIMENTO)


# ================================================================== painel das sócias
def panel(agency, start, end):
    """Números do período (atendimentos iniciados entre `start` e `end`, pelo atendimento que converteu)."""
    from data import engine as E
    from engage.first_live import first_live

    from .invites import sent_by_username

    st = _settings(agency)
    leads = decorate(list(with_attendances(Lead.objects.filter(agency=agency).select_related("creator"))), st)
    sent = sent_by_username(agency)  # seção 4: convite enviado durante o atendimento conta para ele
    rows, by_channel, by_rec, by_pot = {}, {}, {}, {}

    def bump(d, k, field, n=1):
        r = d.setdefault(k, {"atendidos": 0, "primeiro_contato": 0, "horas": [], "conversaram": 0, "convites": 0,
                             "agenciados": 0, "confirmados": 0, "dias": []})
        r[field] += n
        return r

    for lead in leads:
        for a in lead.attendances.all():
            if not (start <= a.started_on <= end):
                continue
            keys = [(rows, (a.channel.name, recruiter_name(a.recruiter))), (by_channel, a.channel.name),
                    (by_rec, recruiter_name(a.recruiter)), (by_pot, POTENTIAL_LABEL.get(lead.potential, "Sem análise"))]
            sent_on = sent.get(lead.username.lower()) if lead.username else None
            invited = bool(sent_on and a.started_on <= sent_on and (a.ended_on is None or sent_on <= a.ended_on))
            for d, k in keys:
                r = bump(d, k, "atendidos")
                if a.first_contact_at:  # horas corridas entre o lead chegar à recrutadora e sair de "Novo"
                    r["primeiro_contato"] += 1
                    r["horas"].append(max((a.first_contact_at - a.created_at).total_seconds(), 0) / 3600)
                if a.reached_conversation:
                    bump(d, k, "conversaram")
                if invited:
                    bump(d, k, "convites")
                if a.end_reason == "agenciado":
                    r = bump(d, k, "agenciados")
                    if a.agenciado_confirmed:
                        r["confirmados"] += 1
                    if lead.agenciado_on:
                        r["dias"].append((lead.agenciado_on - a.started_on).days)

    def finish(d):
        out = []
        for k, r in sorted(d.items(), key=lambda kv: (-kv[1]["agenciados"], -kv[1]["atendidos"], str(kv[0]))):
            r = dict(r)
            r["taxa"] = round(100 * r["agenciados"] / r["atendidos"]) if r["atendidos"] else None
            r["tempo"] = round(sum(r["dias"]) / len(r["dias"])) if r["dias"] else None
            r["horas_1o"] = round(sum(r["horas"]) / len(r["horas"])) if r["horas"] else None
            out.append((k, r))
        return out

    # reativados: agenciados no período cuja origem inicial era outro canal ou outra recrutadora
    reactivated = []
    for lead in leads:
        if lead.agenciado_on and start <= lead.agenciado_on <= end and lead.att and lead.first_att and lead.att.pk != lead.first_att.pk:
            if lead.att.channel_id != lead.first_att.channel_id or lead.att.recruiter_id != lead.first_att.recruiter_id:
                reactivated.append(lead)
    # leads que ficaram livres no período, por recrutadora, e quantos foram assumidos
    freed = {}
    for lead in leads:
        for a in lead.attendances.all():
            day = a.freed_on if a.ended_on else (freed_since(lead, st, a) if lead.sit == LIVRE and a.pk == lead.att.pk else None)
            if a.end_reason == "encerrado":
                continue
            if day and start <= day <= end:
                r = freed.setdefault(recruiter_name(a.recruiter), {"livres": 0, "assumidos": 0})
                r["livres"] += 1
                if a.end_reason == "liberado":
                    r["assumidos"] += 1
    # qualidade dos agenciados do período (dados do Backstage na base de criadores)
    quality = {"agenciados": 0, "com_criador": 0, "primeira_live": 0, "cinco_dias": 0}
    for lead in leads:
        if not (lead.agenciado_on and start <= lead.agenciado_on <= end):
            continue
        quality["agenciados"] += 1
        c = lead.creator
        if c is None:
            continue
        quality["com_criador"] += 1
        snaps = list(c.snapshots.all())
        if first_live(c, snaps):
            quality["primeira_live"] += 1
        ob = E.onboarding_status(c, snaps, st)
        if ob and ob["valid_days"] >= st.onboarding_valid_days:
            quality["cinco_dias"] += 1
    return {"rows": finish(rows), "by_channel": finish(by_channel), "by_recruiter": finish(by_rec),
            "by_potential": finish(by_pot), "reactivated": reactivated,
            "freed": sorted(freed.items(), key=lambda kv: -kv[1]["livres"]), "quality": quality}


def export_rows(agency):
    """Exportação das sócias (CSV)."""
    from .models import LeadInvite

    st = _settings(agency)
    leads = decorate(list(with_attendances(Lead.objects.filter(agency=agency).select_related("contact"))), st)
    invites = {i.username.lower(): i.get_status_display() for i in LeadInvite.objects.filter(agency=agency)}
    yield ["@ TikTok", "@ Instagram", "Nome", "WhatsApp", "Situação", "Status", "Canal", "Originado por", "Recrutadora",
           "Iniciado em", "Próximo contato", "Potencial", "Motivo do potencial", "Canal inicial", "Recrutadora inicial",
           "Atendimentos", "Agenciado em", "Confirmado pela base de criadores", "Convite"]
    for l in leads:
        a, ini = l.att, l.first_att
        contact = getattr(l, "contact", None)
        yield [l.username, l.instagram, l.name, contact.whatsapp if contact else "", l.sit_label,
               STATUS_LABEL.get(a.status, "") if a else "", a.channel.name if a else "", origin_label(a) if a else "",
               recruiter_name(a.recruiter) if a else "", a.started_on.isoformat() if a else "",
               a.next_contact_on.isoformat() if a and a.next_contact_on else "", POTENTIAL_LABEL.get(l.potential, ""),
               l.potential_reason, ini.channel.name if ini else "", recruiter_name(ini.recruiter) if ini else "",
               len(l.attendances.all()), l.agenciado_on.isoformat() if l.agenciado_on else "",
               "sim" if a and a.agenciado_confirmed else "", invites.get(l.username.lower(), "") if l.username else ""]


# ================================================================== planilha das sócias (decisão de 21/12/2026)
def default_export_month(today=None):
    """Mês sugerido na tela: do dia 1 ao 10, o mês que acabou de fechar; depois, o mês corrente."""
    today = today or _today()
    if today.day <= 10:
        last = today.replace(day=1) - dt.timedelta(days=1)
        return last.replace(day=1)
    return today.replace(day=1)


def month_bounds(text):
    """"2026-12" → (01/12/2026, 31/12/2026). Inválido → LeadError."""
    try:
        start = dt.date.fromisoformat(f"{text}-01")
    except (TypeError, ValueError):
        raise LeadError("Mês inválido.")
    nxt = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return start, nxt - dt.timedelta(days=1)


def _naive(value):
    """Data e hora de Brasília sem fuso (o Excel não guarda fuso)."""
    return timezone.localtime(value).replace(tzinfo=None) if value else None


def _yes(value):
    return "" if value is None else ("sim" if value else "não")


def export_workbook(agency, start=None, end=None):
    """Uma planilha do Excel com 3 abas: Leads, Atendimentos e Histórico (o @ em todas, para filtrar um lead).

    Com período: os atendimentos abertos em algum dia do período, o histórico (eventos e observações) do período e os
    leads que aparecem neles ou que chegaram no período. Sem período: tudo. Roda como a sócia logada (o RLS vale)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from .models import LeadInvite

    st = _settings(agency)
    leads = decorate(list(with_attendances(Lead.objects.filter(agency=agency).select_related("contact"))), st)
    by_pk = {l.pk: l for l in leads}

    def day_in(d):
        return d is not None and (start is None or start <= d <= end)

    def att_end(a):
        """Até quando o atendimento contou: encerrado; ou, aberto mas parado, até ficar livre ou bloqueado."""
        if a.ended_on:
            return a.ended_on
        lead = by_pk.get(a.lead_id)
        if lead is not None and lead.att is not None and lead.att.pk == a.pk:
            if lead.sit == LIVRE:
                return lead.freed
            if lead.sit == BLOQUEADO:
                return a.status_since
        return None

    def att_in(a):
        e = att_end(a)
        return start is None or (a.started_on <= end and (e is None or e >= start))

    events = [e for e in LeadEvent.objects.filter(agency=agency).select_related("author", "attendance").order_by("at", "pk")
              if start is None or day_in(_local_date(e.at))]
    notes = [n for n in LeadNote.objects.filter(agency=agency).select_related("author").order_by("created_at", "pk")
             if start is None or day_in(_local_date(n.created_at))]
    touched = {e.lead_id for e in events} | {n.lead_id for n in notes}
    chosen = [l for l in leads if start is None or any(att_in(a) for a in l.attendances.all()) or l.pk in touched
              or day_in(_local_date(l.created_at))]
    invites = {i.username.lower(): i for i in LeadInvite.objects.filter(agency=agency)}

    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="EF4F9B")

    def sheet(ws, title, header, rows):
        ws.title = title
        ws.append(header)
        for row in rows:
            ws.append(row)
        for cell in ws[1]:
            cell.font, cell.fill = head_font, head_fill
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for i, col in enumerate(ws.iter_cols(min_row=1, max_row=min(ws.max_row, 300)), start=1):
            width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 60)
            for c in col[1:]:
                if isinstance(c.value, dt.datetime):
                    c.number_format = "dd/mm/yyyy hh:mm"
                elif isinstance(c.value, dt.date):
                    c.number_format = "dd/mm/yyyy"

    lead_rows = []
    for l in chosen:
        a, ini = l.att, l.first_att
        contact = getattr(l, "contact", None)
        inv = invites.get(l.username.lower()) if l.username else None
        lead_rows.append([
            l.username, l.instagram, l.name, contact.whatsapp if contact else "", l.sit_label,
            STATUS_LABEL.get(a.status, "") if a else "", a.channel.name if a else "", recruiter_name(a.recruiter) if a else "",
            POTENTIAL_LABEL.get(l.potential, ""), l.potential_reason, l.niche, l.followers, _yes(l.does_live),
            ini.channel.name if ini else "", recruiter_name(ini.recruiter) if ini else "", _naive(l.created_at),
            len(l.attendances.all()), l.agenciado_on, _yes(a.agenciado_confirmed) if a and l.agenciado_on else "",
            inv.get_status_display() if inv else "", l.freed, _yes(l.archived) if l.sit == LIVRE else "", l.anonymized_on])
    sheet(wb.active, "Leads", [
        "@ TikTok", "@ Instagram", "Nome", "WhatsApp", "Situação hoje", "Status atual", "Canal atual", "Recrutadora atual",
        "Potencial", "Motivo do potencial", "Nicho", "Seguidores", "Já faz live", "Canal inicial", "Recrutadora inicial",
        "Chegou ao app em", "Atendimentos", "Agenciado em", "Confirmado pelo Backstage", "Convite", "Livre desde",
        "No arquivo", "Dados pessoais apagados em"], lead_rows)

    att_rows = []
    for l in chosen:
        for n, a in enumerate(l.attendances.all(), start=1):
            if not att_in(a):
                continue
            hours = round((a.first_contact_at - a.created_at).total_seconds() / 3600, 1) if a.first_contact_at else None
            att_rows.append([
                l.handle, n, a.channel.name, origin_label(a), recruiter_name(a.recruiter), a.get_opened_as_display(),
                a.account_used, a.origin_detail, a.lead_on, a.started_on, _naive(a.first_contact_at), hours,
                STATUS_LABEL.get(a.status, a.status), a.status_since, a.next_step, a.next_contact_on, _yes(a.reached_conversation),
                _yes(a.qualified), a.ended_on, a.get_end_reason_display() if a.end_reason else "", a.freed_on])
    sheet(wb.create_sheet(), "Atendimentos", [
        "Lead", "Nº do atendimento", "Canal", "Originado por", "Recrutadora", "Como abriu", "Conta de TikTok usada",
        "Detalhe da origem", "Lead em", "Iniciado em", "1º contato em", "Horas até o 1º contato", "Status", "Status desde",
        "Próximo passo", "Próximo contato", "Chegou a conversar", "Qualificado", "Encerrado em", "Motivo do encerramento",
        "Ficou livre em"], att_rows)

    hist = [(e.at, by_pk[e.lead_id].handle if e.lead_id in by_pk else "", EVENT_LABEL.get(e.kind, e.kind),
             recruiter_name(e.author) if e.author else "Rotina ou sistema",
             STATUS_LABEL.get(e.old, e.old), STATUS_LABEL.get(e.new, e.new)) for e in events]
    hist += [(n.created_at, by_pk[n.lead_id].handle if n.lead_id in by_pk else "", "Observação", recruiter_name(n.author),
              "", n.body) for n in notes]
    hist.sort(key=lambda h: h[0])
    sheet(wb.create_sheet(), "Histórico", ["Data e hora", "Lead", "O que aconteceu", "Quem", "Antes", "Depois / texto"],
          [[_naive(h[0]), *h[1:]] for h in hist])
    return wb


# ================================================================== limpeza dos dados pessoais (decisão de 21/12/2026)
def _last_movement(lead):
    """Último dia em que algo aconteceu no lead: atendimento aberto, encerrado, status, atividade, histórico ou
    observação. A análise de perfil que a rotina reenvia não conta (não é contato com a pessoa)."""
    days = [_local_date(lead.created_at)]
    for a in lead.attendances.all():
        days += [a.started_on, a.ended_on, a.status_since, _local_date(a.last_activity_at)]
    last_event = lead.events.order_by("-at").values_list("at", flat=True).first()
    last_note = lead.notes.order_by("-created_at").values_list("created_at", flat=True).first()
    days += [_local_date(last_event), _local_date(last_note)]
    return max(d for d in days if d)


def anonymize_stale(agency, today=None):
    """Rotina diária: lead que não virou criador (livre ou bloqueado) e está parado há `lead_anonymize_after_days`
    (365) perde o telefone, as observações, o nome, o motivo do potencial e os textos da conversa. Ficam o @, o canal,
    as datas e o status. Registra no histórico. Devolve quantos leads foram limpos."""
    today = today or _today()
    st = _settings(agency)
    done = 0
    with system_context():
        for lead in decorate(list(with_attendances(Lead.objects.filter(agency=agency, agenciado_on__isnull=True))), st, today):
            if lead.sit not in (LIVRE, BLOQUEADO):
                continue
            if (today - _last_movement(lead)).days < st.lead_anonymize_after_days:
                continue
            atts = list(lead.attendances.all())
            texts = any(a.summary or a.qualification or a.best_time or a.next_step or a.origin_detail for a in atts)
            if not (texts or lead.name or lead.potential_reason or LeadContact.objects.filter(lead=lead).exists()
                    or LeadNote.objects.filter(lead=lead).exists()):
                continue
            with transaction.atomic():
                LeadContact.objects.filter(lead=lead).delete()
                LeadNote.objects.filter(lead=lead).delete()
                for a in atts:
                    a.summary = a.qualification = a.best_time = a.next_step = a.origin_detail = ""
                    a.save(update_fields=["summary", "qualification", "best_time", "next_step", "origin_detail", "updated_at"])
                lead.name, lead.potential_reason, lead.anonymized_on = "", "", today
                lead.save(update_fields=["name", "potential_reason", "anonymized_on", "updated_at"])
                _event(lead, lead.att, "dados_apagados")
            done += 1
    if done:
        logger.info("leads: dados pessoais apagados de %s lead(s) parados", done)
    return done
