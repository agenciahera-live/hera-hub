"""1:1 marcado pelo próprio criador no app (avaliação da Mariana de 02/12/2026, item 9).

Decisões da Mariana (02/12): vale para todos os criadores; um por mês; a conversa é pelo Meet, com o link enviado
pela gestora no grupo individual (o app não cria nem guarda o link); 30 minutos; marcar com pelo menos 3 dias de
antecedência; remarcar ou cancelar até 3 horas antes; lembrete um dia antes; o criador marca em Perfil › Atalhos e a
tela inicial mostra só o cartão da conversa já marcada.

- A gestora (ou a gestora parceira) cadastra a disponibilidade dela na tela 1:1 da gestão: faixas por dia da semana
  (`MeetingSlot`) e dias sem 1:1 (`MeetingDayOff`). O criador vê só os espaços livres de quem cuida dele
  (`Creator.current_manager`), nas 2 semanas depois da antecedência mínima.
- Os espaços já ocupados por outros criadores são calculados como sistema e só a data e a hora saem daqui: o criador
  nunca vê quem marcou (RLS em web/migrations/0025).
- Marcado: aviso no sininho da gestora e item na fila ("1a1_marcado", mensagem provisória 1A1-MARCADO com o link do
  Meet entre colchetes, que a gestora completa). Na véspera: tarefa na fila ("1a1_amanha") e lembrete no sininho do
  criador (rotina diária); o criador também pode pôr a conversa na agenda do celular (arquivo .ics com alarme).
- Nas telas do criador nunca "horário" nem "prazo": "dia e hora".
"""
import datetime as dt

from django.utils import timezone

from .models import MeetingBooking, MeetingDayOff, MeetingSlot

MINUTES = 30          # duração de cada conversa (decisão a)
NOTICE_DAYS = 3       # marcar com pelo menos 3 dias de antecedência (decisão b)
CHANGE_HOURS = 3      # remarcar ou cancelar até 3 horas antes (decisão c)
WINDOW_DAYS = 14      # o criador vê 2 semanas de espaços, a partir da antecedência mínima
WEEKDAYS_SHORT = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


class MeetingError(Exception):
    pass


def manager_for(creator):
    """Quem conversa com o criador: a gestora parceira do grupo ou a gestora da carteira (None = sem ninguém)."""
    return creator.current_manager()


def _local(d, t):
    return timezone.make_aware(dt.datetime.combine(d, t))


def label(when):
    """'qui, 05/12 às 15:00' (hora de Brasília)."""
    w = timezone.localtime(when)
    return f"{WEEKDAYS_SHORT[w.weekday()]}, {w:%d/%m} às {w:%H:%M}"


def upcoming(creator, now=None):
    """A conversa marcada que ainda não aconteceu (ou None)."""
    now = now or timezone.now()
    return (MeetingBooking.objects.filter(creator=creator, status="marcado", starts_at__gte=now - dt.timedelta(minutes=MINUTES))
            .order_by("starts_at").first())


def _months_used(creator, exclude=None):
    qs = MeetingBooking.objects.filter(creator=creator, status="marcado")
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    return {(b.starts_at.astimezone(timezone.get_current_timezone()).year,
             b.starts_at.astimezone(timezone.get_current_timezone()).month) for b in qs}


def free_slots(creator, now=None, exclude=None):
    """Os espaços livres de quem cuida do criador, por dia: [{"day": date, "label": "qui, 05/12", "times": [datetime]}].
    Fica de fora o mês em que o criador já tem conversa marcada (um por mês), menos a que ele está remarcando."""
    from core.rls import system_context

    now = now or timezone.now()
    mgr = manager_for(creator)
    if mgr is None:
        return []
    first = timezone.localtime(now).date() + dt.timedelta(days=NOTICE_DAYS)
    last = first + dt.timedelta(days=WINDOW_DAYS - 1)
    with system_context():  # disponibilidade e espaços ocupados: só datas e horas, nunca quem marcou
        slots = list(MeetingSlot.objects.filter(manager=mgr, agency=creator.agency))
        offs = set(MeetingDayOff.objects.filter(manager=mgr, day__gte=first, day__lte=last).values_list("day", flat=True))
        taken = set(MeetingBooking.objects.filter(manager=mgr, status="marcado", starts_at__gte=_local(first, dt.time.min),
                                                  starts_at__lte=_local(last, dt.time.max)).values_list("starts_at", flat=True))
    used = _months_used(creator, exclude)
    out = []
    day = first
    while day <= last:
        if day not in offs and (day.year, day.month) not in used:
            times = []
            for s in (x for x in slots if x.weekday == day.weekday()):
                t, end = _local(day, s.start), _local(day, s.end)
                while t + dt.timedelta(minutes=MINUTES) <= end:
                    if t not in taken and t not in times:
                        times.append(t)
                    t += dt.timedelta(minutes=MINUTES)
            if times:
                out.append({"day": day, "label": f"{WEEKDAYS_SHORT[day.weekday()]}, {day:%d/%m}", "times": sorted(times)})
        day += dt.timedelta(days=1)
    return out


def can_change(booking, now=None):
    now = now or timezone.now()
    return booking.status == "marcado" and now <= booking.starts_at - dt.timedelta(hours=CHANGE_HOURS)


def book(creator, starts_at, user, reschedule=None, now=None):
    """Marca a conversa (ou remarca `reschedule`). Confere que o espaço está livre e dentro das regras."""
    from engage.services import notify

    now = now or timezone.now()
    mgr = manager_for(creator)
    if mgr is None:
        raise MeetingError("Ainda não há ninguém da Hera para marcar com você. Fale com a Hera pelo seu grupo.")
    if reschedule is not None and not can_change(reschedule, now):
        raise MeetingError(f"Dá para remarcar até {CHANGE_HOURS} horas antes. Fale com a Hera pelo seu grupo.")
    if reschedule is None and upcoming(creator, now):
        raise MeetingError("Você já tem uma conversa marcada. Para mudar, use “Remarcar”.")
    free = {t for d in free_slots(creator, now, exclude=reschedule) for t in d["times"]}
    if starts_at not in free:
        raise MeetingError("Esse dia e hora não estão mais livres. Escolha outro.")
    if reschedule is not None:
        reschedule.status, reschedule.cancelled_at, reschedule.cancelled_by = "remarcado", now, user
        reschedule.save(update_fields=["status", "cancelled_at", "cancelled_by"])
    b = MeetingBooking.objects.create(agency=creator.agency, creator=creator, manager=mgr, starts_at=starts_at, minutes=MINUTES)
    what = "remarcou" if reschedule is not None else "marcou"
    notify(user=mgr, kind="1a1", url=f"/gestao/creators/{creator.pk}/?tab=1a1",
           title=f"@{creator.username} {what} 1:1 pelo app: {label(starts_at)}",
           body="Crie o link do Meet e envie no grupo individual (a mensagem pronta está na fila).")
    return b


def cancel(booking, user, now=None, by_staff=False):
    from engage.services import notify

    now = now or timezone.now()
    if booking.status != "marcado":
        return booking
    if not by_staff and not can_change(booking, now):
        raise MeetingError(f"Dá para cancelar até {CHANGE_HOURS} horas antes. Fale com a Hera pelo seu grupo.")
    booking.status, booking.cancelled_at, booking.cancelled_by = "cancelado", now, user
    booking.save(update_fields=["status", "cancelled_at", "cancelled_by"])
    if by_staff:
        if booking.creator.user_id:
            notify(user_id=booking.creator.user_id, kind="1a1", url="/conversa/",
                   title=f"Sua conversa com a Hera de {label(booking.starts_at)} foi cancelada",
                   body="Você pode marcar outro dia e hora no app.")
    else:
        notify(user=booking.manager, kind="1a1", url=f"/gestao/creators/{booking.creator_id}/?tab=1a1",
               title=f"@{booking.creator.username} cancelou o 1:1 de {label(booking.starts_at)}", body="")
    return booking


def ics(booking):
    """Arquivo de agenda (.ics) com alarme um dia antes, para o criador pôr a conversa na agenda do celular."""
    start = booking.starts_at.astimezone(dt.timezone.utc)
    end = start + dt.timedelta(minutes=booking.minutes)
    stamp = timezone.now().astimezone(dt.timezone.utc)
    f = "%Y%m%dT%H%M%SZ"
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Hera//Conversa com a Hera//PT", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT", f"UID:conversa-{booking.pk}@hera", f"DTSTAMP:{stamp:{f}}", f"DTSTART:{start:{f}}", f"DTEND:{end:{f}}",
        "SUMMARY:Conversa com a Hera (1:1)", "DESCRIPTION:Pelo Google Meet. O link chega no seu grupo da Hera.",
        "BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY", "DESCRIPTION:Amanhã tem conversa com a Hera", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def daily_reminders(agency, today=None):
    """Rotina diária (como sistema): lembrete no sininho do criador, um dia antes da conversa. Não repete."""
    from engage.services import notify

    today = today or timezone.localdate()
    tomorrow = today + dt.timedelta(days=1)
    sent = 0
    qs = MeetingBooking.objects.filter(agency=agency, status="marcado", reminded_at__isnull=True,
                                       starts_at__gte=_local(tomorrow, dt.time.min), starts_at__lte=_local(tomorrow, dt.time.max))
    for b in qs.select_related("creator"):
        if b.creator.user_id:
            notify(user_id=b.creator.user_id, kind="1a1", url="/conversa/",
                   title=f"Amanhã tem conversa com a Hera, às {timezone.localtime(b.starts_at):%H:%M} 📅",
                   body="Pelo Meet. O link está no seu grupo da Hera.")
            sent += 1
        b.reminded_at = timezone.now()
        b.save(update_fields=["reminded_at"])
    return sent


def queue_items(ctx):
    """Fila do dia: "1a1_marcado" (mensagem com o link do Meet, até o "Enviei") e "1a1_amanha" (tarefa da véspera)."""
    from web.services import QueueItem

    from .models import Contact

    today, now = ctx["today"], ctx["now"]
    out = []
    qs = (MeetingBooking.objects.filter(creator_id__in=ctx["ids"], status="marcado", starts_at__gte=now)
          .select_related("creator").order_by("starts_at"))
    for b in qs:
        when = timezone.localtime(b.starts_at)
        sent = Contact.objects.filter(creator=b.creator, template_code="1A1-MARCADO", sent_at__gte=b.created_at).exists()
        if not sent:
            out.append(QueueItem(b.creator, "1a1_marcado", 1, f"1:1 marcado pelo app: {label(b.starts_at)}",
                                 "Crie o link do Meet, complete a mensagem e envie no grupo individual.", "1A1-MARCADO",
                                 vars={"dia": f"{WEEKDAYS_SHORT[when.weekday()]}, {when:%d/%m}", "hora": f"{when:%H:%M}"}))
        if when.date() == today + dt.timedelta(days=1):
            out.append(QueueItem(b.creator, "1a1_amanha", 2, f"1:1 amanhã às {when:%H:%M}",
                                 "Marcado pelo app, pelo Meet. Depois da conversa, registre o 1:1 na ficha."))
    return out


def for_staff(creators, now=None):
    """Próximas conversas marcadas pelo app dos criadores que este usuário vê (tela 1:1 da gestão)."""
    now = now or timezone.now()
    return list(MeetingBooking.objects.filter(creator__in=creators, status="marcado", starts_at__gte=now)
                .select_related("creator", "manager").order_by("starts_at"))


# ------------------------------------------------------------------ disponibilidade (gestão)
def add_slot(agency, manager, weekday, start, end):
    if weekday not in range(7) or start is None or end is None:
        raise MeetingError("Escolha o dia da semana e as horas.")
    if (dt.datetime.combine(dt.date.today(), end) - dt.datetime.combine(dt.date.today(), start)) < dt.timedelta(minutes=MINUTES):
        raise MeetingError(f"A faixa precisa ter pelo menos {MINUTES} minutos.")
    return MeetingSlot.objects.create(agency=agency, manager=manager, weekday=weekday, start=start, end=end)


def availability(manager, today=None):
    today = today or timezone.localdate()
    return {"slots": list(MeetingSlot.objects.filter(manager=manager)),
            "offs": list(MeetingDayOff.objects.filter(manager=manager, day__gte=today))}
