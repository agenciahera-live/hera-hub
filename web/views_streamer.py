"""Telas do streamer (celular). Cada view só usa o creator ligado ao usuário logado."""
import datetime as dt
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.access import staff_roles
from core.models import AgencySettings, Consent
from crm.models import Creator, CreatorPrivate, CreatorStatus
from data import engine as E
from engage import academy as academy_rules
from engage import battles as battle_rules
from engage import lesson_progress as LP
from engage import models as M
from engage.services import notify, creator_facts, faq_search, matches_audience, render_faq_answer, whatsapp_link

from . import progress as P
from . import services as S
from .app_test import log_use


LEFT_STATUSES = (CreatorStatus.SAIU, CreatorStatus.ANONIMIZADO)


def left_agency(creator):
    """Quem saiu da agência não entra mais no app. Quem está em aviso prévio (em_saida) ainda entra."""
    return creator.status in LEFT_STATUSES


def streamer_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        creator = Creator.objects.filter(user=request.user).first()
        if creator is None:
            if staff_roles(request.user):
                return redirect("g_dashboard")
            return render(request, "streamer/no_access.html", status=403)
        if left_agency(creator):
            return render(request, "streamer/no_access.html", {"left": True}, status=403)
        if creator.partner_group_id and not creator.partner_group.streamer_access_enabled:
            return render(request, "streamer/no_access.html", {"partner": creator.partner_group}, status=403)
        request.creator = creator
        # barra de baixo (avaliação da Mariana, 02/12/2026): Indique e ganhe no lugar de Batalhas para quem tem o programa
        from crm.referrals import eligible

        request.referral_ok = eligible(creator)
        # logo e cor do grupo parceiro no app (03/12/2026; core/branding.py). Hera direta: None, o app fica como sempre.
        from core.branding import brand_for

        request.brand = brand_for(creator)
        log_use(request)  # quem abriu o app no dia e quais áreas usou (passo 3.7, web/app_test.py)
        return view(request, *args, **kwargs)

    return wrapper


@login_required
def root(request):
    roles = staff_roles(request.user)
    if not Creator.objects.filter(user=request.user).exists() and roles:
        # as sócias entram direto no Painel das sócias, o espaço de trabalho delas (22/12/2026); a gestão, no Painel de Gestão
        return redirect("g_panel" if "admin" in roles else "g_dashboard")
    return home(request)


@streamer_required
def home(request):
    """Meu progresso: a tela inicial do app (visão). A lógica fica em web/progress.py."""
    from crm.referrals import eligible

    from engage import achievement_screen

    ctx = P.my_progress(request.creator)
    ctx["nav"] = "home"
    ctx["referral_ok"] = eligible(request.creator)  # Indique e ganhe: só criadores da Hera (passo 4.7)
    ctx["achievements"] = achievement_screen.home_card(request.creator)  # passo 5.3: só depois da estreia
    ctx["has_offers"] = bool(_offers_for(request.creator))  # Benefícios some sem benefício ativo (02/12/2026)
    # avaliação da Mariana de 02/12/2026: o resumo do mês vira um botão que some depois de aberto (5-A) e o cartão
    # "Conte um pouco sobre você" fica até o criador responder ou fechar (3-B)
    from crm.models import AboutAnswer, AboutQuestion

    priv = CreatorPrivate.objects.filter(creator=request.creator).first()
    s = ctx.get("month_summary")
    ctx["summary_button"] = s if s and not (priv and priv.summary_seen_month and priv.summary_seen_month >= s["month"]) else None
    from crm import meetings as MT

    mt = MT.upcoming(request.creator)  # conversa marcada pelo app (02/12/2026, item 9-d): só o cartão da marcada
    ctx["meeting_label"] = MT.label(mt.starts_at) if mt else ""
    ctx["about_card"] = (not (priv and priv.about_card_closed_at)
                         and AboutQuestion.objects.filter(agency=request.creator.agency, active=True).exists()
                         and not AboutAnswer.objects.filter(creator=request.creator).exists())
    return render(request, "streamer/home.html", ctx)


@streamer_required
def achievements(request):
    """Conquistas e prêmios (passo 5.3, etapa d): as conquistas do criador, as Próximas e os prêmios aprovados.
    Só existe depois da data da estreia em Configurações. Regras em engage/achievement_screen.py."""
    from engage import achievement_screen

    if not achievement_screen.enabled(request.creator.agency):
        raise Http404
    ctx = achievement_screen.for_creator(request.creator)
    ctx["nav"] = "home"
    return render(request, "streamer/achievements.html", ctx)


@require_POST
@streamer_required
def first_live_answer(request):
    """Marco da primeira LIVE (passo 5.1): um toque por pergunta, ou "Fechar". As respostas vão para a ficha."""
    from engage import first_live

    c = request.creator
    try:
        ck, first = first_live.answer(c, request.POST.get("q", ""), request.POST.get("v", ""))
    except first_live.CheckinError:
        return redirect("home") if not request.headers.get("HX-Request") else HttpResponse("")
    if first:
        first_live.notify_manager(c, ck)
    if not request.headers.get("HX-Request"):
        return redirect("home")
    if ck.closed_at:
        return HttpResponse("")
    if ck.complete:
        return render(request, "streamer/_first_live.html", {"thanks": True})
    return render(request, "streamer/_first_live.html", {"fl": first_live.card(c)})


@streamer_required
def my_level(request):
    """Meu nível e próximo nível, com a faixa de diamantes de cada nível e os grupos."""
    ctx = P.my_progress(request.creator)
    rules = E.tier_rules(request.creator.agency)
    ctx.update({"nav": "home", "levels": P.level_table(rules), "group_rules": S.group_ranges(request.creator.agency, rules)})
    return render(request, "streamer/level.html", ctx)


@streamer_required
def performance(request):
    """A tela Desempenho foi unida ao Meu progresso (decisão de 14/11/2026). O endereço antigo leva para lá."""
    return redirect("/#meses" if request.GET.get("aba") == "historico" else "/#semanas")


@streamer_required
def campaigns(request):
    c = request.creator
    today = E.tiktok_today()
    facts = creator_facts(c)
    # passo 3.4: uma lista só, com as campanhas em que o criador participa; a campanha do momento vem primeiro
    from engage import campaigns as campaign_rules

    items = S.visible_campaigns(c, facts, today)
    moment = campaign_rules.campaign_of_the_moment(c, items)
    if moment:
        items = [moment["item"]] + [x for x in items if x is not moment["item"]]
    # encerradas: a mesma regra (lista fechada vale só para quem está nela; ver campaign_rules.mark_closed_lists)
    ended = campaign_rules.mark_closed_lists(list(
        M.Campaign.objects.filter(agency=c.agency, published=True, end__lt=today, end__gte=today - dt.timedelta(days=45))
        .exclude(source="backstage", featured=False).order_by("-end")))
    past = [x for x in ended if x.participants.filter(creator=c).exists()
            or (not x.read_at and not x._has_list and matches_audience(x, facts))][:5]
    ctx = {"nav": "camp", "items": items, "moment": moment["item"] if moment else None, "past": past}
    # calendário (avaliação da Mariana de 02/12/2026, item 10): as mesmas campanhas da lista, um mês por vez
    if request.GET.get("ver") == "calendario":
        from . import campaign_calendar

        ctx["cal"] = campaign_calendar.build(items, past, campaign_calendar.parse_month(request.GET.get("mes"), today), today)
    return render(request, "streamer/campaigns.html", ctx)


@streamer_required
def campaign(request, pk):
    c = request.creator
    camp = get_object_or_404(M.Campaign, pk=pk, agency=c.agency, published=True)
    # a mesma regra da lista (engage/campaigns.py): só campanha em que o criador participa e que a gestão oferece
    if camp.pk not in {x["c"].pk for x in S.visible_campaigns(c, creator_facts(c), E.tiktok_today())}:
        raise Http404
    if camp.tiktok_url:
        return redirect(camp.tiktok_url)  # o card abre direto a campanha no TikTok
    return render(request, "streamer/campaign.html", {"nav": "camp", "camp": camp,
                                                       "days_left": (camp.end - E.tiktok_today()).days})


@streamer_required
def academy(request):
    """Hera Academy: módulos que abrem por nível e por marco (regras em engage/academy.py)."""
    c = request.creator
    mods = academy_rules.modules(c)
    done = set(M.LessonProgress.objects.filter(creator=c).values_list("lesson_id", flat=True))
    opened = academy_rules.open_lessons(mods)
    rec = academy_rules.recommended(c, mods=mods)
    # cursos extras (passo 5.4): seção própria, só os liberados para o criador (academy.modules já esconde os outros)
    extras = [m for m in mods if m.course.opens_on == "gestao"]
    # aulas de idiomas ao vivo (30/11/2026): todos os criadores do app, desde o primeiro acesso; link vazio = sem botão
    st = AgencySettings.objects.get(agency=c.agency)
    languages = [(flag, name, url) for flag, name, url in (("🇺🇸", "Inglês", st.academy_english_group_url),
                                                            ("🇪🇸", "Espanhol", st.academy_spanish_group_url)) if url]
    return render(request, "streamer/academy.html", {"nav": "academy", "modules": [m for m in mods if m.course.opens_on != "gestao"],
                                                      "extras": extras, "done": done, "rec": rec, "languages": languages,
                                                      "total": len(opened), "n_done": sum(1 for l in opened if l.pk in done)})


def _open_lesson(request, pk):
    """A aula, se já abriu para este criador. (aula, None) ou (None, resposta para devolver)."""
    c = request.creator
    ls = get_object_or_404(M.Lesson.objects.select_related("course"), pk=pk, course__agency=c.agency, course__published=True)
    is_open, hint = academy_rules.lesson_state(c, ls)
    if not is_open:
        if not hint:  # módulo que não vale para este criador (público) ou curso extra sem liberação
            raise Http404
        messages.info(request, f"“{ls.title}” ainda não abriu. {hint}")
        return None, redirect("academy")
    return ls, None


@streamer_required
def lesson(request, pk):
    """Tela da aula. Link do YouTube: o vídeo toca aqui e o progresso é medido pelo player (lesson_event).
    Sem "Marquei como assistida" (decisão 4-A da Mariana, 02/12/2026): aula antiga com link de outro lugar só abre o
    link ("Assistir a aula", lesson_watch) e fica incompleta. Regras em engage/lesson_progress.py."""
    c = request.creator
    ls, resp = _open_lesson(request, pk)
    if resp:
        return resp
    if request.method == "POST":  # o antigo "Marquei como assistida" não grava mais nada
        return redirect("lesson", pk=ls.pk)
    done = M.LessonProgress.objects.filter(lesson=ls, creator=c).exists()
    yt = LP.youtube_id(ls.video_url)
    resp = render(request, "streamer/lesson.html", {"nav": "academy", "lesson": ls, "done": done, "youtube_id": yt,
                                                     "done_share": str(LP.DONE_SHARE)})  # texto: sem vírgula do pt-BR no JS
    if yt:
        # O player do YouTube recusa tocar (erro 153) sem saber de qual site vem; o padrão do Django ("same-origin")
        # esconde isso. Aqui vai só o endereço do site, nunca a página.
        resp["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp


@streamer_required
def lesson_watch(request, pk):
    """Aula com link de outro lugar: o toque em "Assistir a aula" marca que começou e abre o link."""
    ls, resp = _open_lesson(request, pk)
    if resp:
        return resp
    LP.record_start(request.creator, ls)
    return redirect(ls.video_url)


@require_POST
@streamer_required
def lesson_event(request, pk):
    """O player do YouTube avisa: play (começou), done (~90% assistido) ou erro (o vídeo não toca no app)."""
    ls, resp = _open_lesson(request, pk)
    if resp:
        return HttpResponse(status=404)
    ev = request.POST.get("event")
    if ev == "play":
        LP.record_start(request.creator, ls)
        LP.clear_embed_error(ls)
    elif ev == "done":
        LP.record_done(request.creator, ls)
    elif ev == "erro":
        LP.record_embed_error(ls, request.POST.get("code"))
    else:
        return HttpResponse(status=400)
    return HttpResponse(status=204)


@streamer_required
def profile(request):
    c = request.creator
    priv, _ = CreatorPrivate.objects.get_or_create(creator=c)
    prof = getattr(c, "community", None)
    from crm import awards
    from crm.models import ShippingAddress
    from crm.referrals import eligible
    from engage import achievement_screen

    from engage import plan as plan_rules

    if request.method == "POST" and request.POST.get("a") == "address":  # troféu e placa (passo 5.3, decisão 1)
        try:
            awards.save_address(c, request.POST)
            messages.success(request, "Endereço guardado. A Hera usa só para enviar o seu prêmio. 💜")
        except awards.AwardError as e:
            messages.error(request, str(e))
        return redirect(reverse("profile") + "#endereco")
    if request.method == "POST" and request.POST.get("a") == "reminders":  # lembretes saíram do Meu plano (02/12/2026)
        plan_rules.save_reminders(c, set(request.POST.getlist("on")))
        messages.success(request, "Lembretes salvos.")
        return redirect(reverse("profile") + "#lembretes")
    if request.method == "POST":
        priv.whatsapp = request.POST.get("whatsapp", "")[:30]
        if "godparent" in request.POST:  # carta de Indicações (passo 5.3): Padrinho, Madrinha ou os dois (vazio)
            g = request.POST.get("godparent", "")
            priv.godparent = g if g in dict(CreatorPrivate.GODPARENT) else ""
        priv.save()
        messages.success(request, "Perfil atualizado.")
        return redirect("profile")
    tier, _ = E.official_tier(c)
    show_cq = achievement_screen.enabled(c.agency)
    return render(request, "streamer/profile.html", {"nav": "profile", "c": c, "priv": priv, "prof": prof, "tier": tier,
                                                      "group": creator_facts(c)["group"], "history": c.group_history.all()[:6],
                                                      "manager": c.current_manager(), "achievements_on": show_cq,
                                                      "godparent_on": show_cq and eligible(c),
                                                      "godparent_choices": CreatorPrivate.GODPARENT,
                                                      "address": ShippingAddress.objects.filter(creator=c).first(),
                                                      "physical": awards.physical_to_receive(c),
                                                      "has_offers": bool(_offers_for(c)),
                                                      "reminders": plan_rules.reminders_for(c)})


@streamer_required
def notifications(request):
    qs = M.Notification.objects.filter(user=request.user)[:50]
    items = list(qs)
    M.Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return render(request, "streamer/notifications.html", {"items": items})


@streamer_required
def announcements(request):
    c = request.creator
    facts = creator_facts(c)
    now = timezone.now()
    items = [a for a in M.Announcement.objects.filter(agency=c.agency, publish_at__lte=now) if matches_audience(a, facts) and (not a.expires_at or a.expires_at > now)]
    return render(request, "streamer/announcements.html", {"items": items[:30]})


@streamer_required
def my_month(request, year, month):
    """Resumo de um mês fechado do próprio criador (o mesmo cartão do topo do Meu progresso)."""
    from . import month_summary

    try:
        m = dt.date(year, month, 1)
    except ValueError:
        raise Http404 from None
    if m >= E.month_start(E.tiktok_today()):
        raise Http404  # o mês corrente ainda não fechou
    s = month_summary.for_month(request.creator, m, month_summary.extra_for(request.creator))
    if s:  # abriu o resumo: o botão da tela inicial some (decisão 5-A da Mariana, 02/12/2026)
        priv, _ = CreatorPrivate.objects.get_or_create(creator=request.creator)
        if not priv.summary_seen_month or priv.summary_seen_month < m:
            priv.summary_seen_month = m
            priv.save(update_fields=["summary_seen_month"])
    return render(request, "streamer/month.html", {"nav": "home", "s": s})


@streamer_required
def meeting(request):
    """Conversa com a Hera (1:1 marcado pelo próprio criador; avaliação da Mariana de 02/12/2026, item 9; regras em
    crm/meetings.py). Mostra a conversa marcada (com remarcar, cancelar e "Salvar na minha agenda") ou os dias e
    horas livres de quem cuida do criador. Fica em Perfil › Atalhos; a tela inicial mostra só a conversa marcada."""
    from crm import meetings as MT

    c = request.creator
    now = timezone.now()
    current = MT.upcoming(c, now)
    if request.method == "POST":
        a = request.POST.get("a")
        try:
            if a == "book":
                try:
                    when = dt.datetime.fromisoformat(request.POST.get("when", ""))
                except ValueError:
                    raise MT.MeetingError("Escolha um dia e uma hora da lista.") from None
                again = current if request.POST.get("remarcar") == "1" else None
                b = MT.book(c, when, request.user, reschedule=again, now=now)
                messages.success(request, f"Conversa marcada: {MT.label(b.starts_at)} 📅 O link do Meet chega no seu grupo.")
            elif a == "cancel" and current:
                MT.cancel(current, request.user, now=now)
                messages.success(request, "Conversa cancelada. Quando quiser, é só marcar outra.")
        except MT.MeetingError as e:
            messages.error(request, str(e))
        return redirect("meeting")
    changing = request.GET.get("remarcar") == "1" and current and MT.can_change(current, now)
    ctx = {"nav": "profile", "current": current, "label": MT.label(current.starts_at) if current else "",
           "can_change": bool(current and MT.can_change(current, now)), "changing": changing,
           "has_manager": MT.manager_for(c) is not None, "minutes": MT.MINUTES, "notice_days": MT.NOTICE_DAYS,
           "change_hours": MT.CHANGE_HOURS}
    if not current or changing:
        ctx["days"] = MT.free_slots(c, now, exclude=current if changing else None)
    return render(request, "streamer/meeting.html", ctx)


@streamer_required
def meeting_ics(request, pk):
    """"Salvar na minha agenda": arquivo de agenda (.ics) da conversa, com alarme um dia antes. Só a do próprio criador."""
    from crm import meetings as MT
    from crm.models import MeetingBooking

    b = get_object_or_404(MeetingBooking, pk=pk, creator=request.creator, status="marcado")
    resp = HttpResponse(MT.ics(b), content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="conversa-com-a-hera.ics"'
    return resp


@streamer_required
def about_me(request):
    """"Sobre mim" (avaliação da Mariana de 02/12/2026, itens 11 e 3-B; regras em crm/about.py). No primeiro acesso
    vem depois do cadastro, com "Pular por agora"; depois fica em Perfil › Atalhos. O cartão da tela inicial
    ("Conte um pouco sobre você") aparece até o criador responder alguma pergunta ou fechar o cartão."""
    from crm import about as about_rules

    c = request.creator
    first = (request.POST.get("inicio") or request.GET.get("inicio")) == "1"
    if request.method == "POST":
        if request.POST.get("a") == "close_card":
            priv, _ = CreatorPrivate.objects.get_or_create(creator=c)
            priv.about_card_closed_at = timezone.now()
            priv.save(update_fields=["about_card_closed_at"])
            return redirect("home")
        about_rules.save(c, request.POST)
        if first:
            return redirect("/boas-vindas/?s=3")
        messages.success(request, "Valeu por contar! 💜")
        return redirect("about_me")
    return render(request, "streamer/about_me.html", {"nav": "profile", "about": about_rules.for_creator(c),
                                                       "about_max": about_rules.MAX_LEN, "first": first})


# ---------------------------------------------------------------- Meu plano (passo 3.6)
@streamer_required
def my_plan(request):
    """Meu plano: dias de LIVE, objetivos e lembretes escolhidos pelo criador (regras em engage/plan.py).

    Só mexe no plano do criador logado; objetivo de outra pessoa dá 404 (e o banco também barra)."""
    from engage import plan as plan_rules

    c = request.creator
    if request.method == "POST":
        a = request.POST.get("a")
        try:
            if a == "days":
                plan_rules.save_days(c, request.POST.getlist("day"))
                messages.success(request, "Dias salvos. 💜")
            elif a == "reminders":
                plan_rules.save_reminders(c, set(request.POST.getlist("on")))
                messages.success(request, "Lembretes salvos.")
            elif a == "goal_add":
                lv = request.POST.get("level", "")
                plan_rules.add_goal(c, request.POST.get("kind", ""), int(lv) if lv.isdigit() else None, request.POST.get("text", ""))
                messages.success(request, "Objetivo anotado. 💜")
            elif a in ("goal_done", "goal_undo", "goal_delete"):
                g = get_object_or_404(M.CreatorGoal, pk=request.POST.get("goal") or 0, creator=c)
                if a == "goal_delete":
                    g.delete()
                else:
                    g.done_at = timezone.now() if a == "goal_done" else None
                    g.save(update_fields=["done_at"])
                    if a == "goal_done":
                        messages.success(request, "Parabéns! 🎉")
        except plan_rules.PlanError as e:
            messages.error(request, str(e))
        return redirect("my_plan")
    ctx = plan_rules.for_creator(c)
    ctx["nav"] = "home"
    return render(request, "streamer/plan.html", ctx)


# ---------------------------------------------------------------- Indique e ganhe (passo 4.7)
def _tiktok_link(v):
    import re

    v = (v or "").strip()
    return v if re.match(r"^https://([a-z0-9-]+\.)*tiktok\.com/", v, re.IGNORECASE) else None


@streamer_required
def referral(request):
    """Indique e ganhe: meu link, minhas indicações (só a situação, nunca os números da pessoa indicada), quanto já
    ganhei e as regras do programa (regras em crm/referrals.py). Vale só para criadores da Hera."""
    from crm import referrals as R
    from crm.models import ReferralBand

    c = request.creator
    if not R.eligible(c):
        raise Http404
    priv, _ = CreatorPrivate.objects.get_or_create(creator=c)
    if request.method == "POST" and request.POST.get("a") == "pix":  # dados para receber (parte 2; decisão 2A)
        P_ = request.POST
        try:
            R.save_pix(c, P_.get("full_name", ""), P_.get("cpf", ""), P_.get("key_type", ""), P_.get("key", ""))
            messages.success(request, "Dados do Pix guardados. 💜")
        except R.ReferralError as e:
            messages.error(request, str(e))
        return redirect(reverse("referral") + "#pix")
    if request.method == "POST":
        raw = request.POST.get("link", "")
        link = _tiktok_link(raw)
        if raw.strip() and link is None:
            messages.error(request, "Cole o link de indicação do app do TikTok (começa com https:// e é do tiktok.com).")
        else:
            priv.referral_link = link or ""
            priv.save(update_fields=["referral_link"])
            messages.success(request, "Link guardado. 💜" if link else "Link apagado.")
        return redirect("referral")
    st = AgencySettings.objects.get(agency=c.agency)
    bands = {}
    for b in ReferralBand.objects.filter(agency=c.agency):
        bands.setdefault(b.program_month, []).append(b)
    ctx = R.for_referrer(c)
    from crm.models import PixInfo

    ctx.update({"nav": "referral", "link": priv.referral_link, "st": st, "bands": sorted(bands.items()),
                "pix": PixInfo.objects.filter(creator=c).first(), "key_types": PixInfo.KEY_TYPES})
    return render(request, "streamer/referral.html", ctx)


# ---------------------------------------------------------------- dúvidas (Q&A)
@streamer_required
def faq(request):
    c = request.creator
    cats = {}
    for it in M.FaqItem.objects.filter(agency=c.agency, active=True).order_by("category", "id"):
        cats.setdefault(it.category, []).append(it)
    icons = {"Dia válido": "📅", "Regras do TikTok": "🎯", "Regras da plataforma": "🎯", "Nível": "🏅", "Tier": "🏅", "Batalhas": "⚔️",
             "Campanhas": "🏆", "Regras de LIVE": "🚫", "Público e fã-clube": "💜", "Dinheiro e saque": "💰", "A Hera e os grupos": "👥",
             "Saída": "🚪", "Suporte": "🕘", "Benefícios": "🎁", "Hera Academy": "🎓", "Academy": "🎓"}
    cat = request.GET.get("cat")
    return render(request, "streamer/faq.html", {"cats": [{"name": k, "items": v, "icon": icons.get(k, "❓")} for k, v in cats.items()],
                                                 "open_cat": cat, "open_items": cats.get(cat, []), "nav": "faq"})


@streamer_required
def faq_search_view(request):
    c = request.creator
    q = request.GET.get("q", "").strip()
    results = []
    if len(q) >= 3:
        results = [(it, render_faq_answer(it, c)) for it in faq_search(c.agency, q, user=request.user)]
    return render(request, "streamer/_faq_results.html", {"q": q, "results": results})


@require_POST
@streamer_required
def faq_feedback(request, pk):
    it = get_object_or_404(M.FaqItem, pk=pk, agency=request.creator.agency)
    if request.POST.get("v") == "1":
        M.FaqItem.objects.filter(pk=pk).update(helpful=it.helpful + 1)
        return HttpResponse('<small class="muted">Que bom! 💜</small>')
    M.FaqItem.objects.filter(pk=pk).update(not_helpful=it.not_helpful + 1)
    return HttpResponse('<small class="muted">Valeu por avisar! Vamos melhorar essa resposta.</small>')


ASK_TITLES = {"duvida": "mandou uma dúvida pelo app", "conversa": "pediu uma conversa pelo app",
              "saida": "quer conversar sobre sair da agência"}


@require_POST
@streamer_required
def ask_manager(request):
    """Ajuda › Falar com a Hera: dúvida, pedido de conversa ou conversa sobre a saída. Entra na fila do dia."""
    c = request.creator
    kind = request.POST.get("kind") if request.POST.get("kind") in ASK_TITLES else "duvida"
    q = request.POST.get("question", "").strip()[:1000]
    if not q and kind == "duvida":
        return redirect("faq")
    if not q:
        q = {"conversa": "Quero conversar com a Hera.", "saida": "Quero conversar sobre sair da agência."}[kind]
    M.SupportTicket.objects.create(creator=c, kind=kind, question=q)
    mgr = c.current_manager()
    phone = ""
    if mgr:
        m = mgr.memberships.filter(agency=c.agency).exclude(phone="").first()
        phone = m.phone if m else ""
        notify(user=mgr, kind="duvida", title=f"@{c.username} {ASK_TITLES[kind]}", body=q[:200], url=f"/gestao/creators/{c.pk}/")
    intro = {"duvida": "Oi! Tenho uma dúvida:", "conversa": "Oi! Queria conversar:", "saida": "Oi! Queria conversar sobre sair da agência:"}[kind]
    link = whatsapp_link(phone or c.agency.whatsapp_support, f"{intro} {q}")
    return render(request, "streamer/ask_sent.html", {"link": link, "q": q, "kind": kind})


@streamer_required
def help_account(request):
    """Ajuda › Minha conta foi restringida ou banida: o aviso abre o caso e vai para o topo da fila (crm/account_report.py)."""
    from crm import account_report
    from crm.models import AccountCase

    c = request.creator
    if request.method == "POST":
        when = None
        try:
            when = dt.date.fromisoformat(request.POST.get("when", ""))
        except ValueError:
            pass
        account_report.report(c, request.POST.get("kind", ""), when, request.POST.get("what", "")[:1500], request.POST.get("appeal", ""))
        return render(request, "streamer/help_account_sent.html", {"nav": "faq"})
    sent = M.SupportTicket.objects.filter(creator=c, kind="restricao", status="aberto").order_by("-created_at").first()
    return render(request, "streamer/help_account.html", {"nav": "faq", "kinds": AccountCase.KINDS, "today": timezone.localdate(), "sent": sent})


@streamer_required
def help_exit(request):
    """Ajuda › Sair da agência: as regras de saída (Hera e TikTok) e os casos de inelegibilidade, pela data de entrada."""
    c = request.creator
    st = AgencySettings.objects.get(agency=c.agency)
    day = c.days_in_agency(timezone.localdate())
    return render(request, "streamer/help_exit.html", {"nav": "faq", "day": day, "free_days": st.free_exit_days,
                                                        "early": day is not None and day <= st.free_exit_days,
                                                        "wait_days": st.return_wait_days})


# ---------------------------------------------------------------- benefícios
def _offers_for(c):
    """Benefícios ativos que valem para este criador. Sem nenhum, o atalho some da tela inicial e do Perfil."""
    facts = creator_facts(c)
    today = timezone.localdate()
    return [o for o in M.PartnerOffer.objects.filter(agency=c.agency, active=True)
            if matches_audience(o, facts) and (not o.valid_until or o.valid_until >= today)]


@streamer_required
def offers(request):
    return render(request, "streamer/offers.html", {"items": _offers_for(request.creator)})


@streamer_required
def offer_go(request, pk):
    o = get_object_or_404(M.PartnerOffer, pk=pk, agency=request.creator.agency, active=True)
    M.OfferClick.objects.create(offer=o, user=request.user)
    return redirect(o.url or "offers")


@require_POST
@streamer_required
def offer_used(request, pk):
    o = get_object_or_404(M.PartnerOffer, pk=pk, agency=request.creator.agency)
    M.OfferClick.objects.create(offer=o, user=request.user, used_coupon=True)
    return HttpResponse('<span class="pill cyan">Anotado, valeu! 💜</span>')


# ---------------------------------------------------------------- pesquisas
@streamer_required
def survey(request, pk):
    c = request.creator
    sv = get_object_or_404(M.Survey, pk=pk, agency=c.agency)
    if not sv.is_open() or not matches_audience(sv, creator_facts(c)):
        raise Http404
    if M.SurveyCompletion.objects.filter(survey=sv, user=request.user).exists():
        return render(request, "streamer/survey_done.html", {"sv": sv})
    questions = list(sv.questions.all())
    step = int(request.POST.get("step", request.GET.get("step", 0)))
    answers = request.session.get(f"sv{sv.pk}", {})
    if request.method == "POST":
        q = questions[step]
        val = request.POST.getlist("value") if q.kind == "multi" else [request.POST.get("value", "")]
        answers[str(q.pk)] = [v for v in val if v]
        request.session[f"sv{sv.pk}"] = answers
        step += 1
        if step >= len(questions):
            for q in questions:
                for v in answers.get(str(q.pk), []):
                    M.SurveyAnswer.objects.create(question=q, value=v[:1000], user=None if sv.anonymous else request.user)
            M.SurveyCompletion.objects.create(survey=sv, user=request.user)
            request.session.pop(f"sv{sv.pk}", None)
            return render(request, "streamer/survey_done.html", {"sv": sv, "thanks": True})
    return render(request, "streamer/survey.html", {"sv": sv, "q": questions[step], "step": step, "total": len(questions),
                                                     "progress": step / len(questions), "nps": range(11)})


# ---------------------------------------------------------------- batalhas
@streamer_required
def battles(request):
    """Minhas batalhas: a próxima confirmada com o checklist do dia, os pedidos em aberto e o histórico (passo 3.3)."""
    ctx = battle_rules.for_creator(request.creator)
    ctx["nav"] = "battles"
    return render(request, "streamer/battles.html", ctx)


@require_POST
@streamer_required
def battle_check(request, pk):
    """Marca ou desmarca um item do checklist. Só a batalha confirmada do próprio criador (as outras dão 404)."""
    b = get_object_or_404(M.BattleRequest, pk=pk, creator=request.creator, status="aprovada")
    try:
        battle_rules.toggle_check(b, request.POST.get("item", ""))
    except battle_rules.BattleError:
        raise Http404 from None
    b.save(update_fields=["checklist_done"])
    if request.headers.get("HX-Request"):
        return render(request, "streamer/_battle_checklist.html", {"b": b, "cl": battle_rules.checklist(b)})
    return redirect("battles")


@streamer_required
def battle_new(request):
    """Pedido de batalha oficial pelo modelo do roteiro (BAT-PEDIDO), com a antecedência mínima da agência."""
    c = request.creator
    settings_ = AgencySettings.objects.get(agency=c.agency)
    error, data = None, {}
    if request.method == "POST":
        data = request.POST
        try:
            b = battle_rules.build_request(c, settings_, request.POST)
        except battle_rules.BattleError as e:
            error = str(e)
        else:
            b.save()
            mgr = c.current_manager()
            if mgr:
                notify(user=mgr, kind="batalha", title=f"@{c.username} pediu uma batalha oficial", url="/gestao/batalhas/")
            messages.success(request, "Pedido enviado! A Hera avisa no seu grupo e aqui no app quando a batalha estiver confirmada. 💜")
            return redirect("battles")
    # o botão da aula só aparece se a aula já abriu para este criador (Hera Academy)
    battle_lesson = next((l for l in academy_rules.open_lessons(academy_rules.modules(c)) if l.about_battles), None)
    return render(request, "streamer/battle_new.html", {
        "nav": "battles", "error": error, "data": data, "battle_lesson": battle_lesson, "rounds": M.BattleRequest.ROUNDS_ASK,
        "first_date": battle_rules.earliest_date(settings_), "notice_days": settings_.battle_notice_days})


# ---------------------------------------------------------------- primeiro acesso
def first_access(request):
    """Tela aberta (sem login): o criador informa o @ e o código que recebeu no grupo, cadastra o e-mail e cria a senha.

    Serve também para criar uma senha nova: a Hera gera outro código. A conferência fica em crm/first_access.py."""
    from django.contrib.auth import login
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    from crm import first_access as FA

    if request.user.is_authenticated:
        return redirect("/")
    errors, P = [], request.POST
    if request.method == "POST":
        email, password = P.get("email", "").strip().lower(), P.get("password", "")
        try:
            validate_email(email)
        except ValidationError:
            errors.append("Informe um e-mail válido.")
        if password != P.get("password2", ""):
            errors.append("As duas senhas não são iguais.")
        else:
            try:
                validate_password(password)
            except ValidationError as e:
                errors.extend(e.messages)
        if not errors:
            try:
                user = FA.activate(P.get("handle"), P.get("code"), email, password)
            except FA.AccessError as e:
                errors.append(str(e))
            else:
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                return redirect("/boas-vindas/")
    return render(request, "account/first_access.html", {"errors": errors, "handle": P.get("handle", ""), "code": P.get("code", ""),
                                                         "email": P.get("email", "")})


@login_required
def welcome(request):
    c = Creator.objects.filter(user=request.user).first()
    if c is None:
        return redirect("/")
    if left_agency(c):
        return render(request, "streamer/no_access.html", {"left": True}, status=403)
    step = request.GET.get("s", "1")
    # depois do @ confirmado vem o cadastro (experiência com LIVE e aniversário), uma vez só
    after_confirm = "/boas-vindas/?s=3" if c.track_suggested else "/boas-vindas/?s=c"
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "consent" and request.POST.get("accept"):
            Consent.objects.get_or_create(user=request.user, version=settings.CONSENT_VERSION,
                                          defaults={"ip": request.META.get("REMOTE_ADDR")})
            # quem entrou pelo código já informou o próprio @: não precisa confirmar de novo
            return redirect(after_confirm if c.confirmed_username else "/boas-vindas/?s=2")
        if action == "cadastro":
            from crm.models import TRACKS

            exp = request.POST.get("experience", "")
            if exp in dict(TRACKS):
                c.track_suggested = exp  # só sugere a trilha: quem define é a gestão
                c.save(update_fields=["track_suggested"])
            try:
                day, month = int(request.POST.get("birth_day") or 0), int(request.POST.get("birth_month") or 0)
            except ValueError:
                day = month = 0
            if 1 <= day <= 31 and 1 <= month <= 12:
                priv, _ = CreatorPrivate.objects.get_or_create(creator=c)
                priv.birth_day, priv.birth_month = day, month
                priv.save(update_fields=["birth_day", "birth_month"])
            # depois do cadastro, o "Sobre mim" (02/12/2026, 3-B), com "Pular por agora"
            from crm.models import AboutQuestion

            if AboutQuestion.objects.filter(agency=c.agency, active=True).exists():
                return redirect(reverse("about_me") + "?inicio=1")
            return redirect("/boas-vindas/?s=3")
        if action == "confirm":
            if request.POST.get("is_me") == "1":
                c.confirmed_username = True
                if c.status in (CreatorStatus.PENDENTE, CreatorStatus.CONVIDADO):
                    c.status = CreatorStatus.ATIVO
                c.save(update_fields=["confirmed_username", "status"])
                return redirect(after_confirm)
            mgr = c.current_manager()
            if mgr:
                notify(user=mgr, kind="cadastro", title=f"{request.user.email} disse que o @ {c.username} não é dele(a)", url=f"/gestao/creators/{c.pk}/")
            return render(request, "streamer/welcome.html", {"c": c, "step": "wrong"})
    first = academy_rules.next_open_lesson(c) if step == "4" else None  # a primeira aula aberta da Hera Academy
    has_consent = Consent.objects.filter(user=request.user, version=settings.CONSENT_VERSION).exists()
    if not has_consent:
        step = "1"
    return render(request, "streamer/welcome.html", {"c": c, "step": step, "lesson": first, "consent_version": settings.CONSENT_VERSION})


@login_required
def partner_logo(request, pk):
    """O logo do grupo parceiro (core.PartnerBrand.logo, PNG guardado no banco). Só para quem é da agência: o RLS de
    core_partnerbrand esconde o resto (web/migrations/0026)."""
    from core.models import PartnerBrand

    b = PartnerBrand.objects.filter(partner_group_id=pk).only("logo").first()
    if not b or not b.logo:
        raise Http404
    r = HttpResponse(bytes(b.logo), content_type="image/png")
    r["Cache-Control"] = "private, max-age=604800"  # o endereço muda (?v=) quando o logo muda
    r["X-Content-Type-Options"] = "nosniff"
    return r


def manifest(request):
    from django.http import JsonResponse

    return JsonResponse({
        "name": "Hera Creator Hub", "short_name": "Hera", "start_url": "/", "display": "standalone",
        "background_color": "#fbf3ea", "theme_color": "#fbf3ea", "lang": "pt-BR",
        # ícone de 16/12/2026 (H dourado sobre as ondas da Hera); nome novo para o celular não ficar com o antigo
        "icons": [{"src": "/static/img/app-icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/static/img/app-icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
    })


# Rede primeiro para os arquivos estáticos: a cópia guardada só é usada sem internet.
# (A versão anterior usava a cópia guardada para sempre e mostrava estilos antigos.)
SW = """const C='hera-v2';const OFF='/offline/';
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll([OFF,'/static/css/hera.css'])));self.skipWaiting();});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));});
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;
if(r.mode==='navigate'){e.respondWith(fetch(r).catch(()=>caches.match(OFF)));return;}
if(r.url.includes('/static/')){e.respondWith(fetch(r).then(res=>{if(res.ok){const cp=res.clone();caches.open(C).then(c=>c.put(r,cp));}return res;}).catch(()=>caches.match(r)));}});
"""


def service_worker(request):
    return HttpResponse(SW, content_type="application/javascript")


def offline(request):
    return render(request, "offline.html")
