"""Recrutamento: dados do Backstage para o fechamento e a performance das recrutadoras (etapa 2, 21/12/2026).

Fonte das regras: HERA\\creator-hub\\Hera hub - area recrutamento\\Regras_Fechamento_Recrutadoras_Hera.md.

- O recruta é de quem enviou o convite no Backstage (`InvitationInitiator`, o e-mail do agente). A tabela agente →
  pessoa (`RecruiterAgent`) é cadastrada pelas sócias em Configurações.
- Conta principal da Hera e agente não mapeado: o recruta espera a confirmação das sócias (tela Recrutas do
  Backstage). O que as sócias confirmam, a importação nunca muda.
- O criador é sempre identificado pelo ID do Backstage. O @ só serve para mostrar e para ligar ao lead.
- Datas de entrada em UTC (o mês do recruta é o mês UTC da entrada).
- Portas da rotina: recrutas_mes, atividade_criador, convites_backstage, funil_julia e fechamentos_historicos.
  Reenviar não duplica. Um item com erro não impede os outros.

Só as sócias e a rotina leem e gravam estas tabelas (RLS em web/migrations/0030). As portas rodam como sistema.
"""
import datetime as dt
import re
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from core.models import Membership, Role

from .leads import LeadError, current, normalize_username, recruiter_name
from .models import (BACKSTAGE_INVITE_STATUS, CLOSING_LINE_KIND, BackstageInvite, Creator, CreatorEvaluation,
                     JuliaFunnelDay, Lead, RecruitAttribution, RecruiterAgent, RecruiterClosing, RecruiterClosingLine,
                     RecruitMonth)

MAX_PER_CALL = 5000
INVITE_STATUSES = {k for k, _ in BACKSTAGE_INVITE_STATUS}
LINE_KINDS = {k for k, _ in CLOSING_LINE_KIND}
PAID_KINDS = ("ativo", "graduacao")  # comissão 2 e 3: uma vez por criador
DIAMOND_SOURCES = {"", "incentivos", "dados_do_criador"}


# ================================================================== leitura dos campos
def _items(payload, key):
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise LeadError(f"Envie {{\"{key}\": [...]}}.")
    items = payload[key]
    if len(items) > MAX_PER_CALL:
        raise LeadError(f"Envie no máximo {MAX_PER_CALL} itens por vez.")
    return items


def parse_month(text):
    """"2026-12" → 01/12/2026."""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}", text.strip()):
        raise LeadError("“mes” precisa ser AAAA-MM.")
    try:
        return dt.date.fromisoformat(text.strip() + "-01")
    except ValueError:
        raise LeadError("“mes” precisa ser AAAA-MM.")


def _creator_id(value, required=True):
    v = re.sub(r"\s", "", str(value if value is not None else ""))
    if not v:
        if required:
            raise LeadError("“creator_id” é obrigatório (o ID do criador no Backstage).")
        return ""
    if not re.fullmatch(r"\d{5,32}", v):
        raise LeadError("“creator_id” precisa ser o número do ID do Backstage.")
    return v


def _date(value, field, required=False):
    if value in (None, ""):
        if required:
            raise LeadError(f"“{field}” é obrigatório (AAAA-MM-DD).")
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        raise LeadError(f"“{field}” precisa ser uma data AAAA-MM-DD.")


def _moment(value, field):
    """Data e hora da entrada, em UTC. Aceita "2026-10-01T00:16:00Z", com fuso, ou só a data (meia-noite UTC)."""
    if value in (None, ""):
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        moment = dt.datetime.fromisoformat(text) if "T" in text or " " in text else dt.datetime.fromisoformat(text + "T00:00:00+00:00")
    except ValueError:
        raise LeadError(f"“{field}” precisa ser data e hora (AAAA-MM-DDTHH:MM:SSZ).")
    if timezone.is_naive(moment):
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def _int(value, field, default=0):
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        raise LeadError(f"“{field}” precisa ser um número.")
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise LeadError(f"“{field}” precisa ser um número.")
    if n < 0:
        raise LeadError(f"“{field}” não pode ser negativo.")
    return n


def _bool(value, field, default=None):
    if value is None:
        if default is None:
            raise LeadError(f"“{field}” precisa ser true ou false.")
        return default
    if not isinstance(value, bool):
        raise LeadError(f"“{field}” precisa ser true ou false.")
    return value


def _money(value, field):
    if value in (None, ""):
        return Decimal("0.00")
    try:
        d = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise LeadError(f"“{field}” precisa ser um valor (ex.: 500.00).")
    return d


def _email(value):
    return str(value or "").strip().lower()[:200]


def _creator(agency, tiktok_id):
    return Creator.objects.filter(agency=agency, tiktok_id=tiktok_id).first() if tiktok_id else None


# ================================================================== agentes e de quem é cada recruta
def agents(agency):
    """{"email": {...}, "gerente": {...}} das linhas ativas (para não consultar a cada recruta)."""
    by_email, by_manager = {}, {}
    for a in RecruiterAgent.objects.filter(agency=agency, active=True).select_related("recruiter"):
        if a.email:
            by_email[a.email.lower()] = a
        if a.manager_name:
            by_manager[a.manager_name.strip().lower()] = a
    return {"email": by_email, "gerente": by_manager}


def _apply_agent(att, agent):
    if agent is None:
        att.status, att.recruiter = "nao_mapeado", None
    elif agent.kind == "recrutadora":
        att.status, att.recruiter = "recrutadora", agent.recruiter
    elif agent.kind == "outra_origem":
        att.status, att.recruiter = "fora", None
    else:  # conta principal
        att.status, att.recruiter = "pendente", None


def _fill_creator_recruiter(att):
    """Decisão da Mariana de 21/12/2026: a "recrutadora" da ficha do criador é preenchida pelo Backstage só quando está
    vazia (os avisos do onboarding vão para ela); se for diferente, a tela Recrutas do Backstage mostra "conferir"."""
    c = att.creator
    if c is not None and att.recruiter_id and c.recruited_by_id is None:
        c.recruited_by_id = att.recruiter_id
        c.save(update_fields=["recruited_by"])


def attribute(agency, tiktok_id, *, username="", email="", joined_at=None, creator=None, table=None):
    """Cria ou atualiza "de quem é" um recruta, pelo e-mail de quem convidou. O que as sócias confirmaram fica."""
    table = table or agents(agency)
    att, _ = RecruitAttribution.objects.get_or_create(agency=agency, tiktok_id=tiktok_id)
    if username:
        att.username = username
    if email:
        att.invited_by_email = email
    if joined_at:
        att.joined_at = joined_at
    if creator is not None:
        att.creator = creator
    if not att.by_partners:
        _apply_agent(att, table["email"].get(att.invited_by_email.lower()) if att.invited_by_email else None)
    att.save()
    _fill_creator_recruiter(att)
    return att


def reapply_agents(agency):
    """Depois que as sócias mudam a tabela de agentes: recalcula os recrutas que não foram confirmados à mão."""
    table = agents(agency)
    for att in RecruitAttribution.objects.filter(agency=agency, by_partners=False).select_related("creator"):
        before = (att.status, att.recruiter_id)
        _apply_agent(att, table["email"].get(att.invited_by_email.lower()) if att.invited_by_email else None)
        if (att.status, att.recruiter_id) != before:
            att.save(update_fields=["status", "recruiter", "updated_at"])
            _fill_creator_recruiter(att)


def confirm(att, user, recruiter_id):
    """As sócias dizem de quem é o recruta da conta principal (ou de agente não mapeado). `recruiter_id` vazio = não é
    de recrutadora. Roda como a sócia logada (o RLS só deixa a sócia)."""
    if recruiter_id:
        ok = Membership.objects.filter(agency_id=att.agency_id, role=Role.RECRUTADORA, user_id=recruiter_id).exists()
        if not ok:
            raise LeadError("Escolha uma recrutadora da agência.")
        att.status, att.recruiter_id = "recrutadora", int(recruiter_id)
    else:
        att.status, att.recruiter_id = "fora", None
    att.by_partners, att.confirmed_by, att.confirmed_at = True, user, timezone.now()
    att.save()
    _fill_creator_recruiter(att)
    return att


def undo_confirm(att):
    """Volta o recruta para a regra automática (pelo e-mail de quem convidou)."""
    att.by_partners, att.confirmed_by, att.confirmed_at = False, None, None
    _apply_agent(att, agents(att.agency)["email"].get(att.invited_by_email.lower()) if att.invited_by_email else None)
    att.save()
    return att


# ================================================================== portas da rotina
def receive_recruits(agency, payload):
    """POST /api/importacao/recrutas_mes/ {"mes": "AAAA-MM", "criadores": [...]}."""
    month = parse_month(payload.get("mes") if isinstance(payload, dict) else None)
    items = _items(payload, "criadores")
    table = agents(agency)
    out = {"criados": [], "atualizados": [], "erros": [], "a_confirmar": [], "agentes_nao_mapeados": []}
    unmapped = set()
    for item in items:
        raw = item.get("usuario") if isinstance(item, dict) else None
        try:
            if not isinstance(item, dict):
                raise LeadError("Cada criador precisa ser um objeto.")
            cid = _creator_id(item.get("creator_id"))
            usuario = normalize_username(item.get("usuario"))
            email = _email(item.get("convidado_por"))
            joined = _moment(item.get("entrou_em"), "entrou_em")
            source = str(item.get("fonte_diamantes") or "").strip().lower()
            if source not in DIAMOND_SOURCES:
                raise LeadError("“fonte_diamantes” vale incentivos ou dados_do_criador.")
            fields = {
                "username": usuario, "invited_by_email": email, "joined_at": joined,
                "group_name": str(item.get("grupo") or "").strip()[:120], "left": _bool(item.get("saiu"), "saiu", False),
                "lives": _int(item.get("lives_no_mes"), "lives_no_mes"),
                "valid_days": _int(item.get("dias_validos_no_mes"), "dias_validos_no_mes"),
                "diamonds": _int(item.get("diamantes_no_mes"), "diamantes_no_mes"), "diamonds_source": source,
            }
            creator = _creator(agency, cid)
            with transaction.atomic():
                row, created = RecruitMonth.objects.update_or_create(
                    agency=agency, month=month, tiktok_id=cid, defaults={**fields, "creator": creator})
                att = attribute(agency, cid, username=usuario, email=email, joined_at=joined, creator=creator, table=table)
            out["criados" if created else "atualizados"].append(usuario or cid)
            if att.status == "pendente":
                out["a_confirmar"].append(usuario or cid)
            elif att.status == "nao_mapeado" and email:
                unmapped.add(email)
        except LeadError as e:
            out["erros"].append({"usuario": str(raw or "")[:120], "mensagem": str(e)})
    out["agentes_nao_mapeados"] = sorted(unmapped)
    return out


def receive_evaluations(agency, payload):
    """POST /api/importacao/atividade_criador/ {"mes": "AAAA-MM", "avaliados": [...]}."""
    month = parse_month(payload.get("mes") if isinstance(payload, dict) else None)
    items = _items(payload, "avaliados")
    table = agents(agency)
    out = {"criados": [], "atualizados": [], "erros": [], "gerentes_nao_mapeados": []}
    unmapped = set()
    for item in items:
        raw = item.get("usuario") if isinstance(item, dict) else None
        try:
            if not isinstance(item, dict):
                raise LeadError("Cada avaliado precisa ser um objeto.")
            cid = _creator_id(item.get("creator_id"))
            manager = str(item.get("gerente") or "").strip()[:120]
            fields = {
                "username": normalize_username(item.get("usuario")), "manager_name": manager,
                "joined_on": _date(item.get("entrou_em"), "entrou_em"),
                "valid_days_14d": _int(item.get("dias_validos_14d"), "dias_validos_14d"),
                "qualified": _bool(item.get("qualificado"), "qualificado"),
                "left_on": _date(item.get("saiu_em"), "saiu_em"),
            }
            _, created = CreatorEvaluation.objects.update_or_create(
                agency=agency, month=month, tiktok_id=cid, defaults={**fields, "creator": _creator(agency, cid)})
            out["criados" if created else "atualizados"].append(fields["username"] or cid)
            if manager and manager.lower() not in table["gerente"]:
                unmapped.add(manager)
        except LeadError as e:
            out["erros"].append({"usuario": str(raw or "")[:120], "mensagem": str(e)})
    out["gerentes_nao_mapeados"] = sorted(unmapped)
    return out


def receive_backstage_invites(agency, payload):
    """POST /api/importacao/convites_backstage/ {"convites": [...]}. Chave: @ + data do convite."""
    items = _items(payload, "convites")
    out = {"criados": [], "atualizados": [], "erros": []}
    for item in items:
        raw = item.get("usuario") if isinstance(item, dict) else None
        try:
            if not isinstance(item, dict):
                raise LeadError("Cada convite precisa ser um objeto.")
            usuario = normalize_username(item.get("usuario"))
            if not usuario:
                raise LeadError("“usuario” é obrigatório (o @ do TikTok).")
            status = str(item.get("status_convite") or "").strip().lower()
            if status not in INVITE_STATUSES:
                raise LeadError("“status_convite” vale convidado, entrou, saiu, removido, recusado ou expirado.")
            invited_on = _date(item.get("convidado_em"), "convidado_em", required=True)
            fields = {
                "username": usuario, "tiktok_id": _creator_id(item.get("creator_id"), required=False),
                "name": str(item.get("nome") or "").strip()[:160], "invited_by_email": _email(item.get("convidado_por")),
                "status": status, "joined_on": _date(item.get("entrou_em"), "entrou_em"),
                "left_on": _date(item.get("saiu_em"), "saiu_em"), "exit_reason": str(item.get("motivo_saida") or "").strip()[:300],
            }
            with transaction.atomic():
                inv = BackstageInvite.objects.select_for_update().filter(
                    agency=agency, username__iexact=usuario, invited_on=invited_on).first()
                if inv is None:
                    BackstageInvite.objects.create(agency=agency, invited_on=invited_on, **fields)
                    out["criados"].append(usuario)
                else:
                    if not fields["tiktok_id"]:
                        fields.pop("tiktok_id")  # um reenvio sem ID não apaga o ID que já chegou
                    for k, v in fields.items():
                        setattr(inv, k, v)
                    inv.save()
                    out["atualizados"].append(usuario)
        except LeadError as e:
            out["erros"].append({"usuario": str(raw or "")[:120], "mensagem": str(e)})
    return out


def receive_julia(agency, payload):
    """POST /api/importacao/funil_julia/ {"dias": [{"data", "disparos", ...}]}. Chave: data."""
    items = _items(payload, "dias")
    out = {"criados": [], "atualizados": [], "erros": []}
    names = {"disparos": "sent", "responderam": "replied", "qualificados": "qualified", "codigos": "codes",
             "live_teste": "test_lives", "agenciados": "signed"}
    for item in items:
        raw = item.get("data") if isinstance(item, dict) else None
        try:
            if not isinstance(item, dict):
                raise LeadError("Cada dia precisa ser um objeto.")
            day = _date(item.get("data"), "data", required=True)
            fields = {field: _int(item.get(key), key) for key, field in names.items()}
            _, created = JuliaFunnelDay.objects.update_or_create(agency=agency, day=day, defaults=fields)
            out["criados" if created else "atualizados"].append(day.isoformat())
        except LeadError as e:
            out["erros"].append({"data": str(raw or "")[:20], "mensagem": str(e)})
    return out


def recruiter_by_code(agency, code):
    m = (Membership.objects.filter(agency=agency, role=Role.RECRUTADORA, lead_code__iexact=str(code or "").strip())
         .select_related("user").first())
    return m.user if m else None


def receive_history(agency, payload):
    """POST /api/importacao/fechamentos_historicos/: meses já pagos fora do app. Entram como "fechado" ou "pago" e
    nunca são recalculados. Um mês fechado no app não é sobrescrito (volta em "conflitos"). Linha de comissão 2 ou 3
    sem o ID do criador entra e aparece em "sem_id" (as sócias completam na tela)."""
    items = _items(payload, "fechamentos")
    out = {"criados": [], "atualizados": [], "conflitos": [], "erros": [], "sem_id": []}
    for item in items:
        who = f"{item.get('recrutadora', '')} {item.get('mes', '')}".strip() if isinstance(item, dict) else ""
        try:
            if not isinstance(item, dict):
                raise LeadError("Cada fechamento precisa ser um objeto.")
            recruiter = recruiter_by_code(agency, item.get("recrutadora"))
            if recruiter is None:
                raise LeadError("“recrutadora” não encontrada (use o identificador dos leads: adrielly, fernanda).")
            month = parse_month(item.get("mes"))
            state = str(item.get("estado") or "").strip().lower()
            if state not in ("fechado", "pago"):
                raise LeadError("“estado” vale fechado ou pago.")
            lines = item.get("linhas") or []
            if not isinstance(lines, list):
                raise LeadError("“linhas” precisa ser uma lista.")
            parsed = []
            for ln in lines:
                if not isinstance(ln, dict):
                    raise LeadError("Cada linha precisa ser um objeto.")
                kind = str(ln.get("tipo") or "").strip().lower()
                if kind not in LINE_KINDS:
                    raise LeadError("“tipo” da linha vale primeira_live, ativo, graduacao ou ajuste.")
                parsed.append({"kind": kind, "tiktok_id": _creator_id(ln.get("creator_id"), required=False),
                               "username": normalize_username(ln.get("usuario")), "value": _money(ln.get("valor"), "valor"),
                               "milestone_on": _date(ln.get("data_marco"), "data_marco"),
                               "note": str(ln.get("observacao") or "").strip()[:300]})
            fields = {
                "state": state, "source": "historico", "rule_text": str(item.get("regra") or "").strip()[:2000],
                "fixed": _money(item.get("fixo"), "fixo"), "gross": _money(item.get("bruto"), "bruto"),
                "withholdings": _money(item.get("retencoes"), "retencoes"), "net": _money(item.get("liquido"), "liquido"),
                "paid_on": _date(item.get("pago_em"), "pago_em"), "document": str(item.get("documento") or "").strip()[:120],
            }
            label = f"{item.get('recrutadora')} {month:%Y-%m}"
            with transaction.atomic():
                closing = RecruiterClosing.objects.select_for_update().filter(agency=agency, recruiter=recruiter, month=month).first()
                if closing is not None and closing.source == "app":
                    out["conflitos"].append({"recrutadora": item.get("recrutadora"), "mes": f"{month:%Y-%m}",
                                             "mensagem": "Este mês já tem fechamento no app: não foi sobrescrito."})
                    continue
                if closing is None:
                    closing = RecruiterClosing.objects.create(agency=agency, recruiter=recruiter, month=month, **fields)
                    out["criados"].append(label)
                else:
                    for k, v in fields.items():
                        setattr(closing, k, v)
                    closing.save()
                    closing.lines.all().delete()
                    out["atualizados"].append(label)
                RecruiterClosingLine.objects.bulk_create(
                    [RecruiterClosingLine(agency=agency, closing=closing, **p) for p in parsed])
            for p in parsed:
                if p["kind"] in PAID_KINDS and not p["tiktok_id"]:
                    out["sem_id"].append({"recrutadora": item.get("recrutadora"), "mes": f"{month:%Y-%m}",
                                          "usuario": p["username"], "tipo": p["kind"]})
        except LeadError as e:
            out["erros"].append({"fechamento": who[:60], "mensagem": str(e)})
    return out


def paid_ids(agency, kind):
    """IDs dos criadores que já receberam a comissão 2 ("ativo") ou 3 ("graduacao"), em meses fechados ou pagos."""
    return set(RecruiterClosingLine.objects.filter(agency=agency, kind=kind, closing__state__in=["fechado", "pago"])
               .exclude(tiktok_id="").values_list("tiktok_id", flat=True))


def set_line_id(line, tiktok_id):
    """As sócias completam o ID do criador numa linha do histórico que chegou só com o @."""
    line.tiktok_id = _creator_id(tiktok_id)
    line.save(update_fields=["tiktok_id"])
    return line


# ================================================================== tela das sócias
def default_month(today=None):
    """Do dia 1 ao 10, o mês que acabou de fechar; depois, o mês corrente."""
    today = today or timezone.localdate()
    if today.day <= 10:
        return (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    return today.replace(day=1)


def _lead_recruiters(agency, ids, usernames):
    """Recrutadora do lead no app, por ID do criador (lead ligado à base) ou pelo @."""
    from .leads import with_attendances

    out = {}
    qs = with_attendances(Lead.objects.filter(agency=agency).select_related("creator"))
    for lead in qs:
        att = current(lead)
        if att is None:
            continue
        if lead.creator_id and lead.creator.tiktok_id in ids:
            out[lead.creator.tiktok_id] = att.recruiter
        elif lead.username and lead.username.lower() in usernames:
            out.setdefault(usernames[lead.username.lower()], att.recruiter)
    return out


def overview(agency, month):
    """Tela Recrutas do Backstage: recrutas que entraram no mês (UTC), avaliados do mês, pendências e "conferir"."""
    table = agents(agency)
    recruits = list(RecruitMonth.objects.filter(agency=agency, month=month).select_related("creator__recruited_by"))
    atts = {a.tiktok_id: a for a in RecruitAttribution.objects.filter(agency=agency).select_related("recruiter", "creator__recruited_by")}
    evaluations = list(CreatorEvaluation.objects.filter(agency=agency, month=month))
    nxt = (month.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    ids = {r.tiktok_id for r in recruits} | {e.tiktok_id for e in evaluations}
    names = {r.username.lower(): r.tiktok_id for r in recruits if r.username}
    names.update({e.username.lower(): e.tiktok_id for e in evaluations if e.username})
    lead_rec = _lead_recruiters(agency, ids, names)

    def checks(tiktok_id, att):
        """Diferenças para conferir (sem mudar nada): lead no app com outra recrutadora; ficha do criador com outra."""
        out = []
        if att is None or att.status != "recrutadora":
            return out
        lr = lead_rec.get(tiktok_id)
        if lr is not None and lr.pk != att.recruiter_id:
            out.append(f"no app, o lead é de {recruiter_name(lr)}")
        c = att.creator
        if c is not None and c.recruited_by_id and c.recruited_by_id != att.recruiter_id:
            out.append(f"na ficha do criador está {recruiter_name(c.recruited_by)}")
        return out

    rows = []
    for r in recruits:
        att = atts.get(r.tiktok_id)
        joined_month = r.joined_at.astimezone(dt.timezone.utc).date().replace(day=1) if r.joined_at else None
        rows.append({"r": r, "att": att, "entered_in_month": joined_month == month, "conferir": checks(r.tiktok_id, att)})
    ev_rows = []
    for e in evaluations:
        att = atts.get(e.tiktok_id)
        agent = table["gerente"].get(e.manager_name.lower()) if e.manager_name else None
        notes = checks(e.tiktok_id, att)
        if agent is not None and agent.kind == "recrutadora" and att is not None and att.status == "recrutadora" \
                and agent.recruiter_id != att.recruiter_id:
            notes.append(f"Gerente no Backstage é {recruiter_name(agent.recruiter)}")
        ev_rows.append({"e": e, "att": att, "agent": agent, "conferir": notes,
                        "pendente": agent is None or agent.kind == "conta_principal"})
    pending = [a for a in atts.values() if a.status in ("pendente", "nao_mapeado")]
    pending.sort(key=lambda a: (a.joined_at or timezone.now()), reverse=True)
    unmapped = sorted({a.invited_by_email for a in pending if a.status == "nao_mapeado" and a.invited_by_email})
    unmapped_managers = sorted({e.manager_name for e in evaluations if e.manager_name and e.manager_name.lower() not in table["gerente"]})
    missing_id = list(RecruiterClosingLine.objects.filter(agency=agency, kind__in=PAID_KINDS, tiktok_id="")
                      .select_related("closing__recruiter"))
    return {"month": month, "next_month": nxt, "rows": rows, "evaluations": ev_rows, "pending": pending,
            "unmapped": unmapped, "unmapped_managers": unmapped_managers, "missing_id": missing_id,
            "has_agents": bool(table["email"] or table["gerente"])}
