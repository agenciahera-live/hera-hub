"""Gestão das conquistas (passo 5.3, etapa e; plano da Mariana de 26/11/2026 e decisões 1 a 6 do mesmo dia).

- **Prêmio de cada conquista** (`prize_for`): Troféu de graduação; Troféu Ouro (Graduação no Nível Ouro ou o primeiro
  nível do grupo Ouro, um só por criador); placa nos marcos de Melhor mês de Configurações (no marco que juntou com o
  início de um nível, a placa vai na conquista do nível); Pix nos marcos de Indicações com valor em Configurações.
- **Todo prêmio de conquista passa pelas sócias** (decisão 3): `ensure_prizes` (rotina diária) abre o pedido
  "premiacao" para cada conquista com prêmio que ainda não tem. O criador só vê depois de aprovado. Quem entrou antes
  do app também (decisão 5): as sócias recusam se já foi entregue, ou a gestão marca na ficha "já entregue antes do app"
  (`mark_old_delivery`) e o prêmio aparece como "Entregue em …".
- **Conquista especial** (`propose_special`) e **marco antigo** de antes de outubro (`register_milestone`): a gestão
  propõe na ficha, as sócias decidem no Painel (pedido "conquista") e `on_decided` grava a conquista como sistema.
- **Fora do Indique e ganhe** (`set_exclusion`): só as sócias, sempre com motivo.

Tudo o que grava conquista roda como sistema dentro do serviço (core.rls.system_context), nunca na view.
"""
import datetime as dt
import re

from django.db import transaction
from django.utils import timezone

from core.rls import system_context
from data import engine as E

from . import achievement_cards as AC
from . import achievements as A

_LEVEL = re.compile(r"^nivel-(\d+)$")
_REFERRALS = re.compile(r"^indicacoes-(\d+)$")
OURO = "Troféu Ouro"


class AchievementAdminError(ValueError):
    pass


# ------------------------------------------------------------------ prêmio de cada conquista
def mark_label(t):
    """250000 → "250 mil"; 1000000 → "1 milhão"; 3000000 → "3 milhões"."""
    if t % 1_000_000 == 0:
        n = t // 1_000_000
        return f"{n} {'milhão' if n == 1 else 'milhões'}"
    return f"{t // 1000} mil" if t % 1000 == 0 else f"{t:,}".replace(",", ".")


def referral_prizes(st):
    """Configurações › "10:100,20:50" → {10: Decimal("100"), 20: Decimal("50")} (só valores maiores que zero)."""
    from decimal import Decimal, InvalidOperation

    out = {}
    for part in str(st.achievements_referral_prizes or "").replace(" ", "").split(","):
        if ":" not in part:
            continue
        n, v = part.split(":", 1)
        try:
            value = Decimal(v.replace(",", "."))
        except InvalidOperation:
            continue
        if n.isdigit() and value > 0:
            out[int(n)] = value
    return out


def ouro_tier(groups):
    return next((g.tier_min for g in groups if AC._norm(g.name) == "ouro"), 4)


def prize_for(code, st, rules, groups):
    """(tipo, nome do prêmio, valor em R$) que a conquista dá, ou None (só selo)."""
    if code == "graduacao":
        return ("trofeu", "Troféu de graduação", None)
    if code == "graduacao-nivel-ouro":
        return ("trofeu", OURO, None)
    plaques = A._ints(st.achievements_plaque_marks)
    m = _LEVEL.match(code)
    if m:
        tier = int(m.group(1))
        if tier == ouro_tier(groups):
            return ("trofeu", OURO, None)
        start = next((r.min_diamonds for r in rules if r.tier == tier), None)
        if st.achievements_merge_levels and start in plaques:
            return ("placa", f"Placa de {mark_label(start)}", None)
        return None
    for t in plaques:
        if code == A.best_month_code(t):
            return ("placa", f"Placa de {mark_label(t)}", None)
    m = _REFERRALS.match(code)
    if m:
        value = referral_prizes(st).get(int(m.group(1)))
        if value:
            return ("pix", f"Prêmio de {m.group(1)} indicações", value)
    return None


def name_for(a, groups):
    """Nome da conquista (o mesmo que aparece embaixo da carta)."""
    if a.source == "especial":
        return a.title or "Conquista especial Hera"
    from .achievement_screen import card_for

    return card_for(a.code, groups)["name"]


def _ctx(agency):
    from core.models import AgencySettings
    from data.models import GroupRule

    return AgencySettings.objects.get(agency=agency), E.tier_rules(agency), list(GroupRule.objects.filter(agency=agency))


def _admins(agency):
    from core.models import Membership, Role

    return [m.user for m in Membership.objects.filter(agency=agency, role=Role.ADMIN, active=True).select_related("user")]


def _open_prize(a, kind, title, value, name, today):
    """Abre o pedido às sócias para o prêmio de uma conquista (como o prêmio de campanha do passo 4.6)."""
    from crm.models import ApprovalRequest, Award

    note = ("Recebeu sem data, com o selo “antes do app”. Se o prêmio já foi entregue, não aprove; ou a gestão marca a "
            "entrega antiga na ficha (aba Conquistas).") if a.before_app else ""
    ap = ApprovalRequest.objects.create(agency=a.creator.agency, creator=a.creator, kind="premiacao", item_code="conquista",
                                        reason=f"Conquista {name} · {title}"[:160], note=note)
    return Award.objects.create(agency=a.creator.agency, creator=a.creator, achievement=a, kind=kind, title=title[:160],
                                value=value, campaign_name=f"Conquista {name}"[:120], won_on=a.achieved_on or today,
                                approval=ap, note=("Antes do app" if a.before_app else ""))


def ensure_prizes(agency, today=None):
    """Rotina diária: para cada conquista com prêmio que ainda não tem, abre o pedido às sócias (decisão 3 de 26/11).
    Só a partir da estreia. Um Troféu Ouro por criador. Avisa as sócias uma vez, com o total. Roda como sistema."""
    from crm.models import Award, CreatorStatus

    from .achievement_screen import enabled
    from .models import Achievement
    from .services import notify

    today = today or timezone.localdate()
    st, rules, groups = _ctx(agency)
    if not enabled(agency, E.tiktok_today(), st):
        return []
    has_award = set(Award.objects.filter(agency=agency, achievement__isnull=False).values_list("achievement_id", flat=True))
    ouro = set(Award.objects.filter(agency=agency, kind="trofeu", title=OURO).values_list("creator_id", flat=True))
    created = []
    qs = (Achievement.objects.filter(creator__agency=agency).exclude(pk__in=has_award)
          .exclude(creator__status__in=[CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO]).select_related("creator__agency")
          .order_by("creator_id", "achieved_on", "pk"))
    for a in qs:
        p = prize_for(a.code, st, rules, groups) if a.source != "especial" else None
        if not p:
            continue
        kind, title, value = p
        if title == OURO:
            if a.creator_id in ouro:
                continue
            ouro.add(a.creator_id)
        created.append(_open_prize(a, kind, title, value, name_for(a, groups), today))
    if created:
        n = len(created)
        for u in _admins(agency):
            notify(user=u, kind="aprovacao", url="/gestao/painel/#aprovacoes",
                   title=f"{n} prêmio{'s' if n > 1 else ''} de conquista para aprovar",
                   body="Troféus, placas e prêmios de Indicações. Quem recebeu “antes do app” pode já ter recebido o prêmio.")
    return created


def mark_old_delivery(award, user, on):
    """A gestão marca que o troféu ou a placa de uma conquista já tinha sido entregue (antes do app). O pedido continua
    com as sócias; aprovado, o criador vê "Entregue em …"."""
    from crm import awards

    if award.achievement_id is None or award.kind not in ("trofeu", "placa"):
        raise AchievementAdminError("Só o troféu ou a placa de uma conquista.")
    if on is None or on > timezone.localdate():
        raise AchievementAdminError("Informe a data da entrega (hoje ou antes).")
    if award.status == "a_entregar":
        return awards.deliver(award, user, on)
    if award.status != "aguardando":
        raise AchievementAdminError("Esse prêmio já foi entregue ou não foi aprovado.")
    award.delivered_on, award.delivered_by = on, user
    award.note = f"Entregue antes do app, em {on:%d/%m/%Y} (marcado pela gestão)"[:240]
    award.save(update_fields=["delivered_on", "delivered_by", "note"])
    return award


def deliver_physical(award, user, on):
    """Troféu ou placa enviado: as sócias ou o financeiro marcam (tela Premiações)."""
    from crm import awards

    if award.kind not in ("trofeu", "placa"):
        raise AchievementAdminError("Só troféu ou placa.")
    return awards.deliver(award, user, on)


# ------------------------------------------------------------------ conquista especial e marco antigo
def _notify_request(creator, user, title):
    from .services import notify

    for u in _admins(creator.agency):
        if u.pk != user.pk:
            notify(user=u, kind="aprovacao", url="/gestao/painel/#aprovacoes", title=f"{title}: @{creator.username}",
                   body="Para aprovar no Painel das sócias.")


def propose_special(creator, user, title, text, num, lab, diamonds=None):
    """A gestão propõe a Conquista especial Hera; as sócias aprovam no Painel."""
    from crm.models import ApprovalRequest, Note

    from .models import AchievementRequest
    from .tom import verificar_tom

    title, text = (title or "").strip(), (text or "").strip()
    num, lab = (num or "").strip(), (lab or "").strip().upper()
    if not title or len(title) > 80:
        raise AchievementAdminError("Escreva o nome da conquista (até 80 caracteres).")
    if not num or len(num) > 3:
        raise AchievementAdminError("O número da carta tem de 1 a 3 caracteres.")
    if not lab or len(lab) > 12:
        raise AchievementAdminError("A legenda da carta tem de 1 a 12 caracteres.")
    if len(text) > 240:
        raise AchievementAdminError("O texto tem até 240 caracteres.")
    problems = verificar_tom(" ".join([title, text, lab]))
    if problems:
        raise AchievementAdminError(f"O app do criador não usa {', '.join(problems)}.")
    if diamonds is not None and diamonds <= 0:
        diamonds = None
    prize = f" · prêmio: {diamonds:,} diamantes na LIVE".replace(",", ".") if diamonds else ""
    with transaction.atomic():
        ap = ApprovalRequest.objects.create(agency=creator.agency, creator=creator, kind="conquista", item_code="especial",
                                            reason=f"Conquista especial: {title}{prize}"[:160], note=text, requested_by=user)
        req = AchievementRequest.objects.create(creator=creator, kind="especial", title=title, text=text, num=num, lab=lab,
                                                diamonds=diamonds, approval=ap, requested_by=user)
        Note.objects.create(creator=creator, author=user, body=f"Conquista especial proposta: “{title}”{prize}. Esperando as sócias.")
    _notify_request(creator, user, "Conquista especial para aprovar")
    return req


def milestone_choices(st):
    """Marcos antigos que a gestão registra: os de Melhor mês de Configurações e a Graduação."""
    out = [(A.best_month_code(t), f"{mark_label(t)} num mês") for t in A._ints(st.achievements_best_month)]
    return out + [("graduacao", "Graduação"), ("graduacao-nivel-ouro", "Graduação no Nível Ouro")]


def _resolve(code, st, rules):
    """O marco que juntou com o início de um nível vira a conquista do nível (decisão B de 29/11)."""
    for t in A._ints(st.achievements_best_month):
        if code == A.best_month_code(t) and st.achievements_merge_levels:
            r = next((r for r in rules if r.min_diamonds == t), None)
            if r:
                return f"nivel-{r.tier}", "niveis"
    if code.startswith("graduacao"):
        return code, "comeco"
    return code, "mes"


def register_milestone(creator, user, code, month, delivered_on=None, print_saved=False):
    """Marco de Melhor mês (ou Graduação) de antes do início dos dados, com o print guardado pela gestão."""
    from crm.models import ApprovalRequest, Note

    from .models import Achievement, AchievementRequest

    st, rules, _ = _ctx(creator.agency)
    labels = dict(milestone_choices(st))
    if code not in labels:
        raise AchievementAdminError("Escolha o marco na lista.")
    if month is None:
        raise AchievementAdminError("Informe o mês do marco.")
    month = month.replace(day=1)
    with system_context():
        start = A.data_start(creator.agency)
    if start and month >= E.month_start(start):
        raise AchievementAdminError(f"Marco a partir de {start:%m/%Y} já vem dos dados do Backstage: não precisa registrar.")
    if month > timezone.localdate():
        raise AchievementAdminError("O mês do marco não pode ser no futuro.")
    if not print_saved:
        raise AchievementAdminError("Guarde o print do Backstage no seu drive e marque a caixa.")
    if delivered_on and delivered_on > timezone.localdate():
        raise AchievementAdminError("A data da entrega não pode ser no futuro.")
    final, _ = _resolve(code, st, rules)
    if Achievement.objects.filter(creator=creator, code=final).exists():
        raise AchievementAdminError("Essa conquista já está no app. Se o troféu ou a placa já foi entregue, marque na "
                                    "lista de prêmios desta aba.")
    delivered = f" · prêmio entregue em {delivered_on:%d/%m/%Y}" if delivered_on else ""
    with transaction.atomic():
        ap = ApprovalRequest.objects.create(agency=creator.agency, creator=creator, kind="conquista", item_code="marco",
                                            reason=f"Marco antigo: {labels[code]} em {month:%m/%Y}{delivered}"[:160],
                                            note="Print do Backstage guardado no drive da gestão.", requested_by=user)
        req = AchievementRequest.objects.create(creator=creator, kind="marco", code=code, month=month, title=labels[code],
                                                delivered_on=delivered_on, print_saved=True, approval=ap, requested_by=user)
        Note.objects.create(creator=creator, author=user, body=f"Marco antigo registrado: {labels[code]} em {month:%m/%Y}{delivered}. Esperando as sócias.")
    _notify_request(creator, user, "Marco antigo para aprovar")
    return req


def on_decided(ap, user):
    """Chamado quando as sócias decidem um pedido "conquista" (web/panel.py:decide). Aprovado: grava a conquista e,
    se tiver, o prêmio já aprovado. Roda como sistema (só o sistema grava conquista)."""
    req = getattr(ap, "achievement_request", None)
    if req is None or ap.decision != "aprovar":
        return None
    with system_context(), transaction.atomic():
        a = _grant_special(req, ap, user) if req.kind == "especial" else _grant_milestone(req, ap, user)
        req.achievement = a
        req.save(update_fields=["achievement"])
    return a


def _next_crop(creator, track):
    from .models import Achievement

    last = Achievement.objects.filter(creator=creator, track=track).order_by("-created_at", "-pk").first()
    return AC.next_crop((last.crop_x, last.crop_y) if last else None)


def _grant_special(req, ap, user):
    from crm.models import Award

    from .models import Achievement

    today = timezone.localdate()
    x, y = _next_crop(req.creator, "esp")
    a = Achievement.objects.create(creator=req.creator, code=f"especial-{req.pk}", track="esp", source="especial",
                                   achieved_on=today, title=req.title, text=req.text, num=req.num, lab=req.lab,
                                   crop_x=x, crop_y=y)
    if req.diamonds:
        Award.objects.create(agency=req.creator.agency, creator=req.creator, achievement=a, kind="diamantes",
                             diamonds=req.diamonds, title=req.title[:160], campaign_name="Conquista especial", won_on=today,
                             registered_by=req.requested_by, approval=ap, approved_on=today)
    return a


def _grant_milestone(req, ap, user):
    from crm.models import Award

    from .achievements import _crop
    from .models import Achievement

    today = timezone.localdate()
    st, rules, groups = _ctx(req.creator.agency)
    code, track = _resolve(req.code, st, rules)
    a = Achievement.objects.filter(creator=req.creator, code=code).first()
    exclusive = {"graduacao", "graduacao-nivel-ouro", "oitenta-mil-no-mes"}
    if a is None and not (code in exclusive and Achievement.objects.filter(creator=req.creator, code__in=exclusive).exists()):
        last = {}
        prev = Achievement.objects.filter(creator=req.creator, track=track).order_by("-created_at", "-pk").first()
        if prev:
            last[track] = (prev.crop_x, prev.crop_y)
        x, y = _crop(code, track, last)
        a = Achievement.objects.create(creator=req.creator, code=code, track=track, source="gestao",
                                       achieved_on=E.month_end(req.month), month=req.month, crop_x=x, crop_y=y)
    if a is None:
        return None
    p = prize_for(code, st, rules, groups)
    if p:
        aw = Award.objects.filter(achievement=a).first()
        if aw is None:
            if p[1] == OURO and Award.objects.filter(creator=req.creator, kind="trofeu", title=OURO).exists():
                return a
            Award.objects.create(agency=req.creator.agency, creator=req.creator, achievement=a, kind=p[0], title=p[1],
                                 value=p[2], campaign_name=f"Conquista {name_for(a, groups)}"[:120], won_on=a.achieved_on or today,
                                 registered_by=req.requested_by, approval=ap, approved_on=today,
                                 delivered_on=req.delivered_on, delivered_by=req.requested_by if req.delivered_on else None,
                                 note=f"Entregue antes do app, em {req.delivered_on:%d/%m/%Y}" if req.delivered_on else "")
        elif req.delivered_on and aw.delivered_on is None:
            aw.delivered_on, aw.delivered_by = req.delivered_on, req.requested_by
            aw.note = f"Entregue antes do app, em {req.delivered_on:%d/%m/%Y}"
            aw.save(update_fields=["delivered_on", "delivered_by", "note"])
    return a


# ------------------------------------------------------------------ sininho e fila (etapa f)
FRESH_DAYS = 30  # a conquista nova fica oferecida no rodízio por até 30 dias, até o parabéns ser enviado


def _new_since_launch(qs, launch):
    """Só as conquistas a partir da estreia (as de antes aparecem na tela sem aviso, plano de 26/11)."""
    return qs.filter(before_app=False, achieved_on__gte=launch)


def _names(rows, groups):
    names = [f"“{name_for(a, groups)}”" for a in rows]
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " e " + names[-1]


def notify_new(agency, today=None):
    """Rotina diária: aviso no sininho do criador para cada conquista nova a partir da estreia (várias do mesmo dia
    viram um aviso só). Marca `notified_at` para não repetir. Roda como sistema. Devolve quantos criadores avisou."""
    from crm.models import CreatorStatus

    from .achievement_screen import enabled
    from .models import Achievement
    from .services import notify

    st, _, groups = _ctx(agency)
    if not enabled(agency, today or E.tiktok_today(), st):
        return 0
    rows = list(_new_since_launch(Achievement.objects.filter(creator__agency=agency, notified_at__isnull=True), st.achievements_launch)
                .exclude(creator__status__in=[CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO])
                .select_related("creator").order_by("creator_id", "achieved_on", "pk"))
    by_creator = {}
    for a in rows:
        by_creator.setdefault(a.creator, []).append(a)
    told = 0
    for c, mine in by_creator.items():
        if c.user_id:
            if len(mine) == 1:
                title, body = f"Conquista nova: {name_for(mine[0], groups)} 🏅", "Já está na sua coleção, em Conquistas e prêmios."
            else:
                title, body = f"{len(mine)} conquistas novas 🏅", f"{_names(mine, groups)}. Já estão na sua coleção, em Conquistas e prêmios."
            notify(user_id=c.user_id, kind="conquista", url="/conquistas/", title=title[:160], body=body)
            told += 1
    Achievement.objects.filter(pk__in=[a.pk for a in rows]).update(notified_at=timezone.now())
    return told


def fresh_for_message(creator, today=None):
    """Conquistas novas (a partir da estreia, dos últimos 30 dias) que ainda não ganharam o parabéns da gestão
    (mensagem CONQ-NOVA). Usado pelo rodízio da fila (web/services.py:_pick_rotation). Devolve o texto para a
    mensagem ("a conquista “X”" ou "as conquistas “X” e “Y”") ou "" sem nenhuma."""
    from crm.models import Contact

    from .models import Achievement

    st, _, groups = _ctx(creator.agency)
    if not st.achievements_launch:
        return ""
    today = today or E.tiktok_today()
    since = max(st.achievements_launch, today - dt.timedelta(days=FRESH_DAYS))
    qs = _new_since_launch(Achievement.objects.filter(creator=creator, achieved_on__gte=since), st.achievements_launch)
    last = Contact.objects.filter(creator=creator, template_code="CONQ-NOVA").order_by("-sent_at").first()
    if last:
        qs = qs.filter(updated_at__gt=last.sent_at)
    rows = list(qs.order_by("achieved_on", "pk"))
    if not rows:
        return ""
    return ("a conquista " if len(rows) == 1 else "as conquistas ") + _names(rows, groups)


# ------------------------------------------------------------------ Fora do Indique e ganhe
def is_excluded(creator):
    from crm.models import ReferralExclusion

    return ReferralExclusion.objects.filter(creator=creator, active=True).exists()


def set_exclusion(creator, user, active, reason):
    """Só as sócias (quem chama confere; o banco também barra). Motivo sempre obrigatório."""
    from core.models import AuditLog
    from crm.models import Note, ReferralExclusion

    reason = (reason or "").strip()[:240]
    if not reason:
        raise AchievementAdminError("Escreva o motivo (ex.: contrato diferenciado).")
    ReferralExclusion.objects.update_or_create(creator=creator, defaults={
        "active": bool(active), "reason": reason, "changed_by": user, "changed_at": timezone.now()})
    what = "ficou fora do Indique e ganhe" if active else "voltou para o Indique e ganhe"
    Note.objects.create(creator=creator, author=user, body=f"O criador {what}. Motivo: {reason}")
    AuditLog.objects.create(agency=creator.agency, actor=user, action="indique_fora" if active else "indique_volta",
                            target=f"creator {creator.pk}")


# ------------------------------------------------------------------ quadro da ficha
def board(creator, today=None):
    """O que a aba Conquistas da ficha mostra: as cartas, os prêmios de conquista, os pedidos e a marcação."""
    from crm.models import Award, ReferralExclusion
    from crm.referrals import eligible

    from . import achievement_screen as AS
    from .models import Achievement, AchievementRequest

    st, rules, groups = _ctx(creator.agency)
    rows = list(Achievement.objects.filter(creator=creator))
    tracks = []
    for t in AS.TRACK_ORDER:
        mine = sorted((a for a in rows if a.track == t), key=AS._sort_key)
        if mine:
            tracks.append({"name": AC.TRACK_NAMES[t], "cards": [AS._from_row(a, groups, "") for a in mine]})
    partner = bool(creator.partner_group_id and not creator.partner_group.is_direct)
    return {
        "tracks": tracks, "total": len(rows), "enabled": AS.enabled(creator.agency, today, st), "launch": st.achievements_launch,
        "prizes": list(Award.objects.filter(creator=creator, achievement__isnull=False).select_related("approval", "achievement")),
        "requests": list(AchievementRequest.objects.filter(creator=creator).select_related("approval", "requested_by")[:20]),
        "milestones": milestone_choices(st), "exclusion": ReferralExclusion.objects.filter(creator=creator).first(),
        "partner": partner, "referral_on": eligible(creator),
    }
