"""Estado de cada aula da Hera Academy por criador (pedido da Mariana de 01/12/2026).

Três estados:
- concluída: existe LessonProgress (o mesmo registro de sempre; fila, Painel das sócias e próxima aula continuam
  usando só ele);
- incompleta: existe LessonStart e não existe LessonProgress;
- não iniciada: nenhum dos dois.

Como cada um é gravado:
- aula com link do YouTube: o vídeo toca dentro da tela da aula. Primeiro play = começou; ~90% do vídeo assistido
  (segundos diferentes, não basta pular para o fim) = concluída. O botão "Marquei como assistida" some.
- aula com link de outro lugar: tocar em "Assistir a aula" = começou; "Marquei como assistida" = concluída.
- vídeo do YouTube que não toca no app (incorporação desligada, privado, removido): o criador vê o caminho de
  outro lugar e a gestão recebe o aviso (Lesson.embed_error_at, sininho das sócias e de Conteúdo, Conteúdos).
"""
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlparse

from django.utils import timezone

from core.rls import system_context

from .models import Lesson, LessonProgress, LessonStart

DONE_SHARE = 0.9  # parte do vídeo que precisa ser assistida
EMBED_ERRORS = {
    2: "o link do vídeo está errado",
    5: "o vídeo não toca no navegador",
    100: "o vídeo é privado ou foi removido",
    101: "a incorporação está desligada no YouTube",
    150: "a incorporação está desligada no YouTube",
    152: "a incorporação está desligada no YouTube",
    153: "o YouTube não reconheceu o site do app",
}
_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


# ------------------------------------------------------------------ link do YouTube
def youtube_id(url):
    """O código do vídeo (11 caracteres) de um link do YouTube, ou None para link de outro lugar.
    Aceita youtu.be/ID, youtube.com/watch?v=ID, /embed/ID, /shorts/ID, /live/ID e youtube-nocookie.com."""
    try:
        u = urlparse((url or "").strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    vid = None
    if host == "youtu.be":
        vid = u.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "youtube-nocookie.com", "music.youtube.com"):
        if u.path == "/watch":
            vid = (parse_qs(u.query).get("v") or [""])[0]
        else:
            parts = u.path.strip("/").split("/")
            if len(parts) >= 2 and parts[0] in ("embed", "shorts", "live", "v"):
                vid = parts[1]
    return vid if vid and _ID.match(vid) else None


# ------------------------------------------------------------------ gravar
def record_start(creator, lesson):
    """Primeiro play (ou toque em "Assistir a aula"). Gravado uma vez só; não mexe em aula já concluída."""
    obj, _ = LessonStart.objects.get_or_create(lesson=lesson, creator=creator)
    return obj


def record_done(creator, lesson):
    """Aula concluída: o mesmo registro de sempre. Também grava o começo, se ainda não existia."""
    record_start(creator, lesson)
    obj, _ = LessonProgress.objects.get_or_create(lesson=lesson, creator=creator)
    return obj


def record_embed_error(lesson, code):
    """O player do criador disse que o vídeo não toca no app. Avisa a gestão uma vez (até o problema sumir)."""
    from core.models import Membership, Role

    from .services import notify

    try:
        code = int(code)
    except (TypeError, ValueError):
        code = 0
    if code not in EMBED_ERRORS:
        return False
    with system_context():
        fresh = Lesson.objects.filter(pk=lesson.pk, embed_error_at__isnull=True).update(
            embed_error_at=timezone.now(), embed_error_code=code)
        if fresh:
            agency_id = lesson.course.agency_id
            users = set(Membership.objects.filter(agency_id=agency_id, active=True, role__in=[Role.ADMIN, Role.CONTEUDO])
                        .values_list("user_id", flat=True))
            for uid in users:
                notify(user_id=uid, kind="academy_video", title=f"Aula com vídeo que não toca no app: {lesson.title}",
                       body=f"O YouTube não deixa o vídeo tocar dentro do app ({EMBED_ERRORS[code]}). Os criadores "
                            "assistem pelo link, mas a aula só conta como concluída quando eles marcam. Confira o vídeo "
                            "no YouTube (não listado, com incorporação permitida).",
                       url="/gestao/conteudos/")
    return bool(fresh)


def clear_embed_error(lesson):
    """O vídeo voltou a tocar dentro do app: o aviso some."""
    if lesson.embed_error_at:
        with system_context():
            Lesson.objects.filter(pk=lesson.pk).update(embed_error_at=None, embed_error_code=None)


def embed_problems(agency):
    """Aulas com vídeo que não toca no app (aviso na tela Conteúdos)."""
    return [(l, EMBED_ERRORS.get(l.embed_error_code, "o vídeo não toca no app"))
            for l in Lesson.objects.filter(course__agency=agency, embed_error_at__isnull=False).select_related("course")]


# ------------------------------------------------------------------ resumo para a gestão
@dataclass
class Summary:
    done: int = 0
    started: int = 0
    todo: int = 0
    items: list = field(default_factory=list)  # (aula, "concluida" | "incompleta" | "nao_iniciada", data ou None)

    @property
    def total(self):
        return self.done + self.started + self.todo

    @property
    def share(self):
        return self.done / self.total if self.total else 0


def summarize(open_lessons, done, started, extra_lessons=()):
    """Resumo de um criador. open_lessons: aulas abertas para ele, na ordem; done e started: {lesson_id: data};
    extra_lessons: aulas que ele começou ou concluiu e que não estão mais abertas (contam também)."""
    s = Summary()
    seen = set()
    for l in list(open_lessons) + list(extra_lessons):
        if l.pk in seen:
            continue
        seen.add(l.pk)
        if l.pk in done:
            s.done += 1
            s.items.append((l, "concluida", done[l.pk]))
        elif l.pk in started:
            s.started += 1
            s.items.append((l, "incompleta", started[l.pk]))
        else:
            s.todo += 1
            s.items.append((l, "nao_iniciada", None))
    return s


def creator_summary(creator, mods):
    """Resumo para a ficha, com os módulos que a ficha já calculou (academy.modules)."""
    from .academy import open_lessons

    done = dict(LessonProgress.objects.filter(creator=creator).values_list("lesson_id", "completed_at"))
    started = dict(LessonStart.objects.filter(creator=creator).values_list("lesson_id", "started_at"))
    opened = open_lessons(mods)
    open_ids = {l.pk for l in opened}
    extra = Lesson.objects.filter(pk__in=(set(done) | set(started)) - open_ids, course__published=True).select_related("course")
    return summarize(opened, done, started, extra)


def summaries(creators, agency, today=None):
    """Resumo de vários criadores de uma vez (coluna Academy da lista de Criadores), sem uma consulta por criador.
    Os criadores precisam vir com snapshots e group_history pré-carregados."""
    from core.models import AgencySettings
    from data import engine as E
    from data.models import MonthlyResult

    from .academy import milestones, modules_from, open_lessons
    from .models import Course, ModuleRelease

    creators = list(creators)
    if not creators:
        return {}
    today = today or E.tiktok_today()
    ids = [c.pk for c in creators]
    st = AgencySettings.objects.get(agency=agency)
    rules = E.tier_rules(agency)
    courses = list(Course.objects.filter(agency=agency, published=True).prefetch_related("lessons", "audience_partners"))
    lessons = {l.pk: l for co in courses for l in co.lessons.all()}
    months, released, done, started = {}, {}, {}, {}
    for m in MonthlyResult.objects.filter(creator_id__in=ids):
        months.setdefault(m.creator_id, []).append(m)
    for r in ModuleRelease.objects.filter(creator_id__in=ids):
        released.setdefault(r.creator_id, {})[r.course_id] = r
    for cid, lid, at in LessonProgress.objects.filter(creator_id__in=ids).values_list("creator_id", "lesson_id", "completed_at"):
        done.setdefault(cid, {})[lid] = at
    for cid, lid, at in LessonStart.objects.filter(creator_id__in=ids).values_list("creator_id", "lesson_id", "started_at"):
        started.setdefault(cid, {})[lid] = at
    out = {}
    for c in creators:
        mine = months.get(c.pk, [])
        snaps = list(c.snapshots.all())
        g = next((h for h in c.group_history.all() if h.until is None), None)
        facts = {"tier": _official(mine, today, rules), "group": g.group_name if g else E.FIRST_MONTH,
                 "partner": c.partner_group_id, "app_tester": c.app_tester}
        ms = milestones(c, snaps=snaps, settings_=st, today=today, rules=rules, months=mine)
        d, s = done.get(c.pk, {}), started.get(c.pk, {})
        mods = modules_from(courses, facts, ms, released.get(c.pk, {}), set(d))
        opened = open_lessons(mods)
        open_ids = {l.pk for l in opened}
        extra = [lessons[i] for i in (set(d) | set(s)) - open_ids if i in lessons]
        out[c.pk] = summarize(opened, d, s, extra)
    return out


def _official(months, today, rules):
    from .academy import _official_from

    return _official_from(months, today, rules)
