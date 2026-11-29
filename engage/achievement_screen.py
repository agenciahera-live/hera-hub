"""Tela "Conquistas e prêmios" do criador (passo 5.3, etapa d; plano da Mariana de 26/11/2026).

Três partes: as conquistas guardadas (`engage_achievement`, por trilha, com a data ou o selo "antes do app"), as
Próximas (no máximo 3, em cinza, uma por trilha, sem dizer quanto falta) e os Prêmios aprovados pelas sócias, com a
situação da entrega. Entra no app num cartão do Meu progresso e num link do Perfil.

- A tela só existe a partir da data da estreia em Configurações (`enabled`); antes disso, nem o cartão aparece.
- O criador só lê as conquistas e os prêmios dele (RLS em web/migrations/0018 e 0019). O prêmio que espera as sócias,
  ou que não foi aprovado, não aparece. Nada de ranking, comparação, sequência ou contagem do que falta.
- Nas Próximas, troféu e placa aparecem junto com o marco (`PRIZE_HINTS`, provisório até os prêmios por conquista irem
  para Configurações na etapa e); prêmio da trilha Indicações e da Conquista especial nunca aparece antes.
"""
import datetime as dt
import re

from data import engine as E

from . import achievement_cards as AC
from . import achievements as A

TRACK_ORDER = ["comeco", "niveis", "mes", "casa", "ind", "esp"]
MAX_UPCOMING = 3
STARTERS = ["primeira-live", "cinco-dias-validos", "contagem-14-dias"]
EXCLUSIVE = {"graduacao", "graduacao-nivel-ouro", "oitenta-mil-no-mes"}
# Prêmio físico que aparece nas Próximas junto com o marco (plano de 26/11: "os criadores já conhecem esses prêmios").
# Provisório: na etapa e, os prêmios por conquista vão para Configurações.
PLAQUE_MARKS = (250_000, 500_000, 1_000_000, 3_000_000)
TROPHIES = {"graduacao": "Troféu de graduação", "graduacao-nivel-ouro": "Troféu Ouro"}

_LEVEL = re.compile(r"^nivel-(\d+)$")
_DOMAIN = re.compile(r"^dominio-nivel-(\d+)$")
_YEARS = re.compile(r"^tempo-(\d+)-anos$")


def enabled(agency, today=None, settings_=None):
    """A tela existe a partir da data da estreia (Configurações › conquistas: data da estreia)."""
    from core.models import AgencySettings

    st = settings_ or AgencySettings.objects.get(agency=agency)
    today = today or E.tiktok_today()
    return bool(st.achievements_launch and today >= st.achievements_launch)


# ------------------------------------------------------------------ cartas
def card_for(code, groups, state="conquistada", crop=None, num=None, lab=None, gender=""):
    """A carta de uma conquista pelo código (nível, domínio, N anos ou do catálogo)."""
    m = _LEVEL.match(code) or _DOMAIN.match(code)
    if m:
        return AC.level_card(int(m.group(1)), groups, state=state, domain=code.startswith("dominio-"), crop=crop)
    m = _YEARS.match(code)
    if m and int(m.group(1)) >= 3:
        return AC.years_card(int(m.group(1)), state=state, crop=crop)
    return AC.card(code, state=state, num=num, lab=lab, crop=crop, gender=gender)


def _from_row(a, groups, gender):
    state = "antes" if a.before_app else "conquistada"
    crop = (a.crop_x, a.crop_y)
    if a.source == "especial":
        c = AC.card("conquista-especial", state=state, num=a.num, lab=a.lab, crop=crop)
        c["name"] = a.title or "Conquista especial Hera"
    else:
        c = card_for(a.code, groups, state=state, crop=crop, num=a.num or None, gender=gender)
    c["a"] = a
    c["when"] = _when(a)
    return c


def _when(a):
    """O texto embaixo da carta: a data, o mês (conquista de mês fechado) ou "antes do app"."""
    if a.before_app or not a.achieved_on:
        return "Antes do app"
    if a.code == "recorde-pessoal" and a.value:
        return f"{_int(a.value)} 💎 em {_month(a.month or a.achieved_on)}"
    if a.code == "um-milhao-de-novo":
        return f"{a.count} meses com 1 milhão · o mais recente em {_month(a.month or a.achieved_on)}"
    if a.month:
        return _month(a.month)
    return f"{a.achieved_on:%d/%m/%Y}"


MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]


def _month(d):
    return f"{MONTHS[d.month - 1]} de {d.year}"


def _int(n):
    return f"{int(n):,}".replace(",", ".")


def _order(code):
    """Ordem natural dentro da trilha: nível, meses de casa, marco do mês, número de indicações."""
    m = _LEVEL.match(code) or _DOMAIN.match(code)
    if m:
        return int(m.group(1)) + (0.5 if code.startswith("dominio-") else 0)
    m = re.match(r"^tempo-(\d+)-(mes|meses|ano|anos)$", code)
    if m:
        return int(m.group(1)) * (12 if m.group(2).startswith("ano") else 1)
    m = re.match(r"^melhor-mes-(\d+)-(mil|milhao|milhoes)$", code)
    if m:
        return int(m.group(1)) * (1000 if m.group(2) == "mil" else 1_000_000)
    m = re.match(r"^indicacoes-(\d+)$", code)
    if m:
        return int(m.group(1))
    return STARTERS.index(code) if code in STARTERS else 0


def _sort_key(a):
    """Antes do app primeiro (sem data, na ordem natural); depois pela data em que conquistou."""
    return (0 if a.before_app else 1, a.achieved_on or dt.date.min, _order(a.code), a.created_at)


# ------------------------------------------------------------------ Próximas
def _prize_hint(code, rules, groups, merge):
    if code in TROPHIES:
        return TROPHIES[code]
    m = _LEVEL.match(code)
    if m:
        tier = int(m.group(1))
        if tier == next((g.tier_min for g in groups if AC._norm(g.name) == "ouro"), 4):
            return "Troféu Ouro"
        start = next((r.min_diamonds for r in rules if r.tier == tier), None)
        return "Placa" if merge and start in PLAQUE_MARKS else ""
    m = re.match(r"^melhor-mes-", code)
    if m:
        marks = {A.best_month_code(t): t for t in PLAQUE_MARKS}
        return "Placa" if code in marks else ""
    return ""


def upcoming(creator, have, st, rules, groups, start, today):
    """As Próximas: a próxima conquista de cada trilha que faz sentido agora, no máximo 3 (ordem das trilhas).

    - Começo: 1ª LIVE e 5 dias válidos até conquistar; a contagem dos 14 dias só enquanto os 14 dias estão abertos;
      depois, a Graduação só nos 3 primeiros meses; depois deles, "80 mil num mês" (se não juntou com um nível).
    - Níveis: o nível seguinte (o Nível 2 para quem está no Nível 1), só depois dos 14 dias para quem acabou de entrar;
      no último nível, o Domínio dele.
    - Melhor mês: o próximo marco, depois do primeiro mês fechado com o primeiro marco da lista de Configurações.
    - Tempo de casa: o próximo. Indicações: Padrinho/Madrinha e depois o próximo marco (só com a trilha ligada).
    O que deixou de ser possível some sem aviso. Nunca diz quanto falta."""
    j = A.joined_date(creator)
    covered = A.entry_covered(creator, start)
    level_starts = {r.min_diamonds for r in rules}
    merge = st.achievements_merge_levels
    out = []

    # Começo
    onboarding_end = j + dt.timedelta(days=st.onboarding_window_days - 1) if j else None
    starting = bool(covered and onboarding_end and today <= onboarding_end and "contagem-14-dias" not in have)
    nxt = None
    if covered:
        for code in STARTERS:
            if code in have:
                continue
            if code == "contagem-14-dias" and not starting:
                continue
            nxt = code
            break
    if nxt is None and not starting and not (EXCLUSIVE & have) and j:
        window_end = j + dt.timedelta(days=st.graduation_window_days - 1)
        if today <= window_end:
            nxt = "graduacao"
        elif not (merge and st.graduation_diamonds in level_starts):
            nxt = "oitenta-mil-no-mes"
    if nxt:
        out.append(("comeco", nxt))

    # Níveis
    if not starting and rules:
        levels = [int(m.group(1)) for m in map(_LEVEL.match, have) if m]
        top = max(levels, default=0)
        max_tier = max(r.tier for r in rules)
        if max(top, 1) + 1 <= max_tier:
            out.append(("niveis", f"nivel-{max(top, 1) + 1}"))
        elif top >= A.DOMAIN_FROM_LEVEL and f"dominio-nivel-{top}" not in have:
            out.append(("niveis", f"dominio-nivel-{top}"))

    # Melhor mês
    raw = A._ints(st.achievements_best_month)
    if raw:
        best = max((m.diamonds for m in A.closed_months(creator, today)), default=0)
        if best >= raw[0]:
            marks = [t for t in raw if not (merge and t in level_starts)]
            code = next((A.best_month_code(t) for t in marks if A.best_month_code(t) not in have), None)
            if code:
                out.append(("mes", code))

    # Tempo de casa
    if j:
        for k in range(60):
            months_n = A.TENURE_MONTHS[k] if k < len(A.TENURE_MONTHS) else 24 + 12 * (k - len(A.TENURE_MONTHS) + 1)
            code = A.tenure_code(months_n)
            if code not in have and A.add_months(j, months_n) > today:
                out.append(("casa", code))
                break

    # Indicações
    if A.referral_track_on(creator):
        code = "padrinho-madrinha" if "padrinho-madrinha" not in have else next(
            (f"indicacoes-{t}" for t in A._ints(st.achievements_referrals) if f"indicacoes-{t}" not in have), None)
        if code:
            out.append(("ind", code))

    return [(track, code, _prize_hint(code, rules, groups, merge) if track != "ind" else "") for track, code in out[:MAX_UPCOMING]]


# ------------------------------------------------------------------ a tela
def for_creator(creator, today=None):
    """Tudo o que a tela Conquistas e prêmios mostra para o criador logado (só os dados dele)."""
    from core.models import AgencySettings
    from crm.models import Award, CreatorPrivate
    from data.models import GroupRule

    from .models import Achievement

    today = today or E.tiktok_today()
    st = AgencySettings.objects.get(agency=creator.agency)
    rules = E.tier_rules(creator.agency)
    groups = list(GroupRule.objects.filter(agency=creator.agency))
    gender = CreatorPrivate.objects.filter(creator=creator).values_list("godparent", flat=True).first() or ""
    rows = list(Achievement.objects.filter(creator=creator))
    have = {a.code for a in rows}

    tracks = []
    for t in TRACK_ORDER:
        mine = sorted((a for a in rows if a.track == t), key=_sort_key)
        if mine:
            tracks.append({"code": t, "name": AC.TRACK_NAMES[t], "cards": [_from_row(a, groups, gender) for a in mine]})

    nexts = []
    for track, code, prize in upcoming(creator, have, st, rules, groups, A.data_start(creator.agency), today):
        c = card_for(code, groups, state="proxima", gender=gender)
        c["prize"] = prize
        nexts.append(c)

    prizes = []
    for aw in (Award.objects.filter(creator=creator, approved_on__isnull=False)
               .only("title", "campaign_name", "kind", "diamonds", "value", "won_on", "delivered_on")
               .order_by("-won_on", "-pk")):
        prizes.append({"what": aw.title, "where": aw.campaign_name, "prize": aw.prize_label, "won_on": aw.won_on,
                       "status": f"Entregue em {aw.delivered_on:%d/%m/%Y}" if aw.delivered_on else "A Hera vai entregar",
                       "delivered": bool(aw.delivered_on)})

    launch = st.achievements_launch
    fresh = [a.pk for a in rows if launch and not a.before_app and a.achieved_on and a.achieved_on >= launch]
    return {"tracks": tracks, "upcoming": nexts, "prizes": prizes, "fresh": fresh, "total": len(rows)}


def home_card(creator, today=None):
    """O cartão do Meu progresso: as 3 conquistas mais recentes (ou, sem nenhuma ainda, as Próximas). None sem estreia."""
    if not enabled(creator.agency, today):
        return None
    data = for_creator(creator, today)
    cards = [c for t in data["tracks"] for c in t["cards"]]
    recent = sorted(cards, key=lambda c: (c["a"].achieved_on or dt.date.min, c["a"].created_at), reverse=True)[:3]
    return {"recent": recent, "upcoming": data["upcoming"] if not recent else [], "total": data["total"]}
