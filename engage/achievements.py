"""Conquistas: quando cada uma é ganha (passo 5.3, etapa b; plano da Mariana de 26/11/2026).

Especificação: HERA\\creator-hub\\conquistas\\"Conquistas e prêmios - plano para o Claude Code.md". Visual (cartas) em
engage/achievement_cards.py.

Regras que valem para todas:
- Tudo sai dos dados do Backstage já guardados no app (snapshots e meses fechados) e das indicações do Indique e ganhe.
- A conquista é gravada com a data e **nunca some**: `apply` só cria ou, nas que se repetem ("1 milhão de novo" e o
  recorde pessoal), atualiza para cima. Nada aqui apaga uma conquista.
- Nenhuma conquista por horas ou dias acumulados (só as regras do TikTok da trilha Começo). Sem sequência que quebra,
  sem comparação com outro criador.
- Valores nunca fixos no código: graduação, 14 dias e níveis vêm de Configurações e dos Tiers; marcos de Melhor mês e
  de Indicações também (AgencySettings.achievements_*).

Quem entrou antes do app (etapa c): quem entrou antes do início dos dados (outubro de 2026) recebe os níveis e o
tempo de casa conquistados antes da estreia sem data, com o selo "antes do app" (`before_app_codes`). Os marcos do
começo não valem para essas pessoas (`entry_covered`); Melhor mês dos meses que estão nos dados fica com a data.
A rotina diária chama `daily`, que só calcula depois da data da estreia em Configurações. O aviso no sininho e o item
na fila ficam para a etapa f. Tudo roda como sistema (core.rls.system_context), como a rotina.
"""
import datetime as dt
from dataclasses import dataclass

from django.db import transaction

from data import engine as E

from . import achievement_cards as AC

ONE_MILLION = 1_000_000  # "1 milhão de novo": o número está no nome da conquista
DOMAIN_MONTHS = 3  # Domínio do Nível: 3 meses fechados no nível ou acima, sem precisar ser seguidos
DOMAIN_FROM_LEVEL = 2  # o Nível 1 vale para todo mês fechado (seria igual ao tempo de casa): domínio a partir do 2
RECORD_MIN_MONTHS_BEFORE_APP = 3  # recorde de quem entrou antes do app: só depois de 3 meses fechados no app (26/11, 4)
TENURE_MONTHS = [1, 3, 6, 12, 18, 24]  # depois de 2 anos, um por ano
BEFORE_APP_TRACKS = {"niveis", "casa"}  # o que quem entrou antes do app recebe sem data na estreia (plano de 26/11)


@dataclass
class Fact:
    code: str
    track: str
    on: dt.date
    month: dt.date = None
    count: int = 1
    value: int = None
    num: str = ""
    repeat: bool = False  # "1 milhão de novo" e recorde: a mesma linha é atualizada


# ------------------------------------------------------------------ ajudantes
def _ints(csv):
    out = []
    for part in str(csv or "").replace(" ", "").split(","):
        if part.isdigit() and int(part) > 0:
            out.append(int(part))
    return sorted(set(out))


def joined_date(creator):
    return creator.joined_at.astimezone(dt.timezone.utc).date() if creator.joined_at else None


def data_start(agency):
    """Primeiro dia com dados do Backstage na agência (os dados começam em outubro de 2026)."""
    from data.models import CreatorSnapshot

    first = CreatorSnapshot.objects.filter(creator__agency=agency).order_by("period_start").values_list("period_start", flat=True).first()
    return first


def entry_covered(creator, start):
    """A entrada do criador está dentro dos dados: dá para saber a 1ª LIVE, os 5 dias e os 14 dias."""
    j = joined_date(creator)
    return bool(j and start and j >= start)


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    last = E.month_end(dt.date(y, m, 1)).day
    return dt.date(y, m, min(d.day, last))


def tenure_code(months):
    if months < 12:
        return f"tempo-{months}-{'mes' if months == 1 else 'meses'}"
    if months == 12:
        return "tempo-1-ano"
    if months == 18:
        return "tempo-18-meses"
    return f"tempo-{months // 12}-anos"


def best_month_code(threshold):
    if threshold % ONE_MILLION == 0:
        n = threshold // ONE_MILLION
        return f"melhor-mes-{n}-{'milhao' if n == 1 else 'milhoes'}"
    if threshold % 1000 == 0:
        return f"melhor-mes-{threshold // 1000}-mil"
    return f"melhor-mes-{threshold}"


def closed_months(creator, today):
    """Meses fechados com a Hera (mês corrente fica de fora: o nível oficial é o do mês fechado)."""
    j = joined_date(creator)
    out = []
    for m in creator.monthly.filter(month__lt=E.month_start(today)).order_by("month"):
        if j is None or E.month_end(m.month) >= j:
            out.append(m)
    return out


def _tier(m, rules):
    return m.tier or E.tier_for(m.diamonds, rules)


def ouro_min(rules, groups):
    """Diamantes do início do grupo Ouro (Nível 4 nos Tiers de hoje): "Graduação no Nível Ouro"."""
    g = next((g for g in groups if AC._norm(g.name) == "ouro"), None)
    tier = g.tier_min if g else 4
    r = next((r for r in rules if r.tier == tier), None)
    return r.min_diamonds if r else 150_000


def fourteen_days_on(creator, snaps, settings_):
    """Dia em que a contagem dos 14 dias do TikTok fechou (dias válidos e horas de Configurações), ou None.
    A mesma conta do Meu progresso (data.engine.onboarding_status); a data é a da leitura em que fechou."""
    snaps = snaps if snaps is not None else list(creator.snapshots.all())
    ob = E.onboarding_status(creator, snaps, settings_)
    if not ob or not ob["met"]:
        return None
    j = joined_date(creator)
    vd = hours = 0
    for iv in E.intervals(snaps):
        if iv.end < j or iv.end > ob["end"]:
            continue
        vd, hours = vd + iv.valid_days, hours + iv.hours
        if vd >= settings_.onboarding_valid_days and hours >= settings_.onboarding_hours:
            return iv.end
    return ob["end"]


def referral_track_on(creator):
    """Trilha Indicações: só criadores da Hera (grupo parceiro, como Lunow e Impulse, fica de fora).
    A marcação "Fora do Indique e ganhe" das sócias entra na etapa e."""
    from crm import referrals

    return referrals.eligible(creator)


# ------------------------------------------------------------------ o que os dados dizem
def facts_for(creator, today=None, settings_=None, rules=None, groups=None, start=None):
    """Todas as conquistas que os dados de hoje sustentam, com a data em que cada uma foi ganha. Não grava nada."""
    from core.models import AgencySettings
    from crm.models import Referral
    from data.models import GroupRule

    from . import first_live

    today = today or E.tiktok_today()
    settings_ = settings_ or AgencySettings.objects.get(agency=creator.agency)
    rules = rules if rules is not None else E.tier_rules(creator.agency)
    groups = groups if groups is not None else list(GroupRule.objects.filter(agency=creator.agency))
    start = start if start is not None else data_start(creator.agency)
    j = joined_date(creator)
    out = {}

    def add(f):
        out.setdefault(f.code, f)

    snaps = list(creator.snapshots.all())
    covered = entry_covered(creator, start)

    # ---- Começo: 1ª LIVE, 5 dias válidos e 14 dias (só para quem entrou depois do início dos dados)
    if covered:
        fl = first_live.first_live(creator, snaps)
        if fl and fl["end"] >= j:
            add(Fact("primeira-live", "comeco", max(fl["date"], j)))
        need_days = settings_.onboarding_valid_days
        total = 0
        for iv in E.intervals(snaps):
            if iv.end < j:
                continue
            total += iv.valid_days
            if total >= need_days:
                add(Fact("cinco-dias-validos", "comeco", iv.end))
                break
        on = fourteen_days_on(creator, snaps, settings_)
        if on:
            add(Fact("contagem-14-dias", "comeco", on))

    months = closed_months(creator, today)

    # ---- Graduação (uma só) ou, depois dos 3 primeiros meses, "80 mil num mês"
    grad = settings_.graduation_diamonds
    if j:
        window_end = j + dt.timedelta(days=settings_.graduation_window_days - 1)
        graduated = False
        for m in months:
            if m.diamonds >= grad and m.month <= window_end:
                code = "graduacao-nivel-ouro" if m.diamonds >= ouro_min(rules, groups) else "graduacao"
                add(Fact(code, "comeco", E.month_end(m.month), month=m.month))
                graduated = True
                break
        # Decisão da Mariana de 29/11/2026 (B): com a chave ligada, "80 mil num mês" igual ao início de um nível
        # (o Nível 3) vira só a conquista do nível. A Graduação continua: é regra do TikTok, não um marco.
        merged_80 = settings_.achievements_merge_levels and grad in {r.min_diamonds for r in rules}
        if not graduated and not merged_80:
            m = next((m for m in months if m.diamonds >= grad and m.month > window_end), None)
            if m:
                add(Fact("oitenta-mil-no-mes", "comeco", E.month_end(m.month), month=m.month))

    # ---- Níveis: o primeiro mês fechado em cada nível (subir dois de uma vez conta os dois) e o Domínio
    reached = 0
    at_or_above = {}
    for m in months:
        tier = _tier(m, rules)
        for lvl in range(reached + 1, tier + 1):
            add(Fact(f"nivel-{lvl}", "niveis", E.month_end(m.month), month=m.month))
        reached = max(reached, tier)
        for lvl in range(DOMAIN_FROM_LEVEL, tier + 1):
            at_or_above[lvl] = at_or_above.get(lvl, 0) + 1
            if at_or_above[lvl] == DOMAIN_MONTHS:
                add(Fact(f"dominio-nivel-{lvl}", "niveis", E.month_end(m.month), month=m.month))

    # ---- Melhor mês: marcos, 1 milhão de novo e recorde pessoal
    level_starts = {r.min_diamonds for r in rules}
    thresholds = [t for t in _ints(settings_.achievements_best_month)
                  if not (settings_.achievements_merge_levels and t in level_starts)]
    for m in months:
        for t in thresholds:
            if m.diamonds >= t:
                add(Fact(best_month_code(t), "mes", E.month_end(m.month), month=m.month))
    million = [m for m in months if m.diamonds >= ONE_MILLION]
    if len(million) >= 2:
        last = million[-1]
        add(Fact("um-milhao-de-novo", "mes", E.month_end(last.month), month=last.month, count=len(million),
                 num=f"{len(million)}×", repeat=True))
    if len(months) >= (2 if covered else RECORD_MIN_MONTHS_BEFORE_APP):
        best = max(months, key=lambda m: (m.diamonds, -m.month.toordinal()))
        if best is not months[0] and best.diamonds > 0:  # recorde = passou um mês anterior dele
            add(Fact("recorde-pessoal", "mes", E.month_end(best.month), month=best.month, value=best.diamonds,
                     num=AC.short_diamonds(best.diamonds), repeat=True))

    # ---- Tempo de casa (da data de entrada no Backstage)
    from crm.models import CreatorStatus

    if j and creator.status not in (CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO):
        for k in range(60):  # 1, 3, 6, 12, 18 e 24 meses; depois um por ano
            months_n = TENURE_MONTHS[k] if k < len(TENURE_MONTHS) else 24 + 12 * (k - len(TENURE_MONTHS) + 1)
            on = add_months(j, months_n)
            if on > today:
                break
            add(Fact(tenure_code(months_n), "casa", on))

    # ---- Indicações (indicações válidas pelo regulamento, somadas desde o início)
    if referral_track_on(creator):
        valid = list(Referral.objects.filter(referrer=creator, status="valida", decided_at__isnull=False).order_by("decided_at"))
        for t in _ints(settings_.achievements_referrals):
            if len(valid) >= t:
                add(Fact(f"indicacoes-{t}", "ind", valid[t - 1].decided_at.astimezone(dt.timezone.utc).date()))
        done = [fourteen_days_on(r.referred, None, settings_)
                for r in Referral.objects.filter(referrer=creator).exclude(status="nao_validada").select_related("referred")]
        first_done = min((d for d in done if d), default=None)
        if first_done:
            add(Fact("padrinho-madrinha", "ind", first_done))
    return out


# ------------------------------------------------------------------ gravação (nunca apaga)
def _crop(code, track, last_crop):
    if code in AC.CATALOG:
        return AC.CATALOG[code][4]
    if code.startswith("nivel-") and int(code.split("-")[1]) in AC.LEVEL_CROPS:
        return AC.LEVEL_CROPS[int(code.split("-")[1])]
    if code.startswith("dominio-nivel-") and int(code.rsplit("-", 1)[1]) in AC.DOMAIN_CROPS:
        return AC.DOMAIN_CROPS[int(code.rsplit("-", 1)[1])]
    return AC.next_crop(last_crop.get(track))  # conquista nova sem recorte no catálogo: o próximo da lista


def apply(creator, facts, before_app_codes=()):
    """Grava o que ainda não existe e atualiza para cima as que se repetem. Devolve as conquistas criadas agora.

    `before_app_codes`: as que entram sem data, com o selo "antes do app" (etapa c)."""
    from .models import Achievement

    with transaction.atomic():
        existing = {a.code: a for a in Achievement.objects.select_for_update().filter(creator=creator)}
        last_crop = {}
        for a in sorted(existing.values(), key=lambda a: (a.created_at, a.pk)):
            last_crop[a.track] = (a.crop_x, a.crop_y)
        # graduação, graduação ouro e 80 mil: uma só por criador (a primeira gravada vale)
        exclusive = {"graduacao", "graduacao-nivel-ouro", "oitenta-mil-no-mes"}
        has_exclusive = bool(exclusive & set(existing))
        created = []
        for f in sorted(facts.values(), key=lambda f: (f.on, f.code)):
            a = existing.get(f.code)
            if a is not None:
                if f.repeat and ((f.count or 0) > a.count or (f.value or 0) > (a.value or 0)):
                    a.count, a.value, a.num = max(a.count, f.count or 1), max(a.value or 0, f.value or 0) or None, f.num
                    a.achieved_on, a.month = f.on, f.month
                    a.notified_at = None  # recorde novo ou mais um mês de 1 milhão: avisa de novo (etapa f)
                    a.save(update_fields=["count", "value", "num", "achieved_on", "month", "updated_at", "notified_at"])
                continue
            if f.code in exclusive:
                if has_exclusive:
                    continue
                has_exclusive = True
            before = f.code in before_app_codes
            x, y = _crop(f.code, f.track, last_crop)
            a = Achievement.objects.create(
                creator=creator, code=f.code, track=f.track, achieved_on=None if before else f.on, before_app=before,
                month=None if before else f.month, count=f.count or 1, value=f.value, num=f.num, crop_x=x, crop_y=y,
                source="antes" if before else "dados")
            last_crop[f.track] = (x, y)
            existing[f.code] = a
            created.append(a)
        return created


def before_app_codes(creator, facts, settings_, start):
    """As conquistas que entram sem data, com o selo "antes do app" (etapa c).

    Só para quem entrou antes do início dos dados (não dá para saber quando chegou a cada nível) e só para os
    níveis (até o mais alto dos meses fechados antes da estreia, com o Domínio) e o tempo de casa conquistados antes
    da data da estreia. O que vem depois da estreia entra com a data, como para todo mundo."""
    launch = settings_.achievements_launch
    if not launch or entry_covered(creator, start):
        return set()
    return {f.code for f in facts.values() if f.track in BEFORE_APP_TRACKS and f.on < launch}


def compute(creator, today=None, settings_=None, start=None, **kw):
    """Calcula e grava as conquistas de um criador. Devolve as criadas agora (nunca apaga nenhuma).
    Para vários criadores, use `compute_agency` (o início dos dados é buscado uma vez só)."""
    from core.models import AgencySettings

    settings_ = settings_ or AgencySettings.objects.get(agency=creator.agency)
    start = start if start is not None else data_start(creator.agency)
    facts = facts_for(creator, today=today, settings_=settings_, start=start, **kw)
    return apply(creator, facts, before_app_codes(creator, facts, settings_, start))


def compute_agency(agency, today=None, creators=None):
    """Conquistas de todos os criadores da agência que ainda estão na casa. Devolve {criador: [criadas agora]}.
    As configurações, os Tiers, os grupos e o início dos dados são lidos uma vez só (a busca do início dos dados
    é a parte cara: ~1 s no banco de demonstração)."""
    from core.models import AgencySettings
    from crm.models import Creator, CreatorStatus
    from data.models import GroupRule

    kw = {"today": today or E.tiktok_today(), "settings_": AgencySettings.objects.get(agency=agency),
          "rules": E.tier_rules(agency), "groups": list(GroupRule.objects.filter(agency=agency)), "start": data_start(agency)}
    qs = creators if creators is not None else Creator.objects.filter(agency=agency).exclude(
        status__in=[CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO])
    out = {}
    for c in qs.select_related("agency", "partner_group"):
        created = compute(c, **kw)
        if created:
            out[c] = created
    return out


def daily(agency, today=None):
    """Rotina diária (etapa c): calcula as conquistas da agência só a partir da data da estreia em Configurações.
    Vazia, ou ainda no futuro, não grava nada. Devolve {criador: [criadas agora]}."""
    from core.models import AgencySettings

    today = today or E.tiktok_today()
    launch = AgencySettings.objects.get(agency=agency).achievements_launch
    if not launch or today < launch:
        return {}
    return compute_agency(agency, today=today)
