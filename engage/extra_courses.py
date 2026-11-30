"""Cursos extras da Hera Academy (passo 5.4; visão, "Cursos extras: temas por nicho e outros cursos que a Hera quiser
oferecer, como organização financeira"; decisão 3A da Mariana de 23/11/2026).

- Curso extra = módulo com "Só com liberação da gestão" (`Course.opens_on="gestao"`), cadastrado em Hera Academy.
- A gestão libera para vários criadores de uma vez (`release`), filtrando por nível, grupo, trilha e nicho
  (`matching`). Sem filtro = todos que a pessoa vê. A sócia vê a agência inteira; a gestora, só a carteira dela
  (core.access.scoped_creators, e o banco também barra).
- Cada lote fica guardado (`ExtraReleaseBatch`) e pode ser desfeito (`undo`): saem as liberações do lote, as aulas
  assistidas ficam. A liberação vale para quem estava no filtro naquele dia (não segue sozinha quem entrar depois).
- Quem recebe ganha um aviso no app e uma nota na linha do tempo, como na liberação pela ficha.
- No app, os cursos extras ficam numa seção própria, "Cursos extras", depois dos módulos (templates/streamer/academy.html).
"""
from django.db import transaction
from django.utils import timezone

from data import engine as E

GROUPS = ["Primeiro Mês", "Bronze", "Prata", "Ouro", "Diamante"]


class ExtraCourseError(ValueError):
    pass


def extra_courses(agency):
    from .models import Course

    return list(Course.objects.filter(agency=agency, opens_on="gestao", published=True).order_by("order", "title"))


def clean_filters(data, max_tier=10):
    """Filtros da tela (GET ou POST) → dicionário guardado no lote."""
    from crm.models import NICHES, TRACKS

    def _int(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    f = {"level_min": _int(data.get("level_min")), "level_max": _int(data.get("level_max")),
         "groups": [g for g in data.getlist("group") if g in GROUPS],
         "tracks": [t for t in data.getlist("track") if t in dict(TRACKS)],
         "niches": [n for n in data.getlist("niche") if n in dict(NICHES)]}
    for k in ("level_min", "level_max"):
        if f[k] is not None and not 1 <= f[k] <= max_tier:
            f[k] = None
    if f["level_min"] and f["level_max"] and f["level_min"] > f["level_max"]:
        f["level_min"], f["level_max"] = f["level_max"], f["level_min"]
    return f


def describe(f):
    """Os filtros em uma frase (fica no histórico)."""
    from crm.models import NICHES, TRACKS

    parts = []
    lo, hi = f.get("level_min"), f.get("level_max")
    if lo and hi:
        parts.append(f"Nível {lo}" if lo == hi else f"Nível {lo} a {hi}")
    elif lo:
        parts.append(f"Nível {lo} ou mais")
    elif hi:
        parts.append(f"até o Nível {hi}")
    if f.get("groups"):
        parts.append("grupo " + ", ".join(f["groups"]))
    if f.get("tracks"):
        parts.append("trilha " + ", ".join(dict(TRACKS)[t] for t in f["tracks"]))
    if f.get("niches"):
        parts.append("nicho " + ", ".join(dict(NICHES)[n] for n in f["niches"]))
    return " · ".join(parts) or "todos"


def matching(creators, f, today=None):
    """Quem está no filtro hoje, entre os criadores que a pessoa vê (quem saiu fica de fora).

    Nível = o Tier do último mês fechado (sem mês fechado, Nível 1), como na lista de Creators; grupo = o grupo atual."""
    from crm.models import CreatorStatus
    from data.models import MonthlyResult

    today = today or E.tiktok_today()
    qs = creators.exclude(status__in=[CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO])
    if f.get("tracks"):
        qs = qs.filter(track__in=f["tracks"])
    if f.get("niches"):
        qs = qs.filter(niche__in=f["niches"])
    rows = list(qs.prefetch_related("group_history").order_by("username"))
    lo, hi = f.get("level_min"), f.get("level_max")
    tiers = {}
    if lo or hi:
        pm = E.prev_month(today)
        tiers = {m.creator_id: (m.tier or 1) for m in MonthlyResult.objects.filter(creator__in=[c.pk for c in rows], month=pm)}
    out = []
    for c in rows:
        if lo or hi:
            t = tiers.get(c.pk, 1)
            if (lo and t < lo) or (hi and t > hi):
                continue
        if f.get("groups"):
            g = next((h.group_name for h in c.group_history.all() if h.until is None), "")
            if g not in f["groups"]:
                continue
        out.append(c)
    return out


def preview(course, creators):
    """Quem recebe agora e quem já tinha o curso liberado."""
    from .models import ModuleRelease

    have = set(ModuleRelease.objects.filter(course=course, creator__in=[c.pk for c in creators]).values_list("creator_id", flat=True))
    return [c for c in creators if c.pk not in have], [c for c in creators if c.pk in have]


def release(course, creators, user, f):
    """Libera o curso extra para os criadores do filtro (os que ainda não tinham). Devolve o lote."""
    from crm.models import Note

    from .models import ExtraReleaseBatch, ModuleRelease
    from .services import notify

    if course.opens_on != "gestao":
        raise ExtraCourseError("Escolha um curso extra (módulo com “Só com liberação da gestão”).")
    new, _ = preview(course, creators)
    if not new:
        raise ExtraCourseError("Ninguém novo no filtro: todos já tinham o curso liberado.")
    with transaction.atomic():
        batch = ExtraReleaseBatch.objects.create(agency=course.agency, course=course, filters=f, description=describe(f)[:240],
                                                 created_by=user, count=len(new))
        ModuleRelease.objects.bulk_create([ModuleRelease(creator=c, course=course, released_by=user, batch=batch) for c in new])
        Note.objects.bulk_create([Note(creator=c, author=user, body=f"Hera Academy: curso extra “{course.title}” liberado "
                                                                    f"(lote de {timezone.localdate():%d/%m}: {batch.description}).")
                                  for c in new])
    for c in new:
        if c.user_id:
            notify(user_id=c.user_id, kind="academy", title="Um curso extra abriu para você na Hera Academy",
                   body=course.title, url="/academy/#extras")
    return batch


def undo(batch, user):
    """Desfaz o lote: saem as liberações dele (as aulas assistidas ficam). Sem aviso ao criador."""
    from crm.models import Note

    if batch.undone_at:
        raise ExtraCourseError("Este lote já foi desfeito.")
    with transaction.atomic():
        ids = list(batch.releases.values_list("creator_id", flat=True))
        batch.releases.all().delete()
        batch.undone_at, batch.undone_by = timezone.now(), user
        batch.save(update_fields=["undone_at", "undone_by"])
        Note.objects.bulk_create([Note(creator_id=cid, author=user, body=f"Hera Academy: liberação do curso extra "
                                                                          f"“{batch.course.title}” desfeita (lote de {timezone.localtime(batch.created_at):%d/%m}).")
                                  for cid in ids])
    return len(ids)
