"""Calendário das campanhas no app do criador (avaliação da Mariana de 02/12/2026, item 10).

- Mostra só as campanhas que o criador já vê na lista (decisão: "apenas as deles"; a regra de 18/11 continua):
  as abertas que valem para ele (`engage.campaigns.creator_campaigns`) e as encerradas da lista "Encerradas".
- Um mês por vez, de segunda a domingo (como o Meu plano). Cada dia mostra um pontinho por campanha que está
  aberta naquele dia; embaixo, a legenda com a cor, o nome e as datas. Encerradas ficam em cinza.
- Nada de posição, ranking ou comparação: só as datas.
"""
import calendar
import datetime as dt

from .services import MONTHS_PT

COLORS = ["#2bc4c4", "#ef4f9b", "#e3b23c", "#8a63c9", "#553a2d"]  # turquesa, rosa, dourado, lilás, marrom
PAST_COLOR = "#b9aea6"
WEEKDAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def parse_month(text, today):
    """'2026-12' → 1º de dezembro de 2026; vazio ou inválido → o mês de hoje."""
    try:
        y, m = (int(x) for x in (text or "").split("-"))
        return dt.date(y, m, 1)
    except (ValueError, TypeError):
        return today.replace(day=1)


def build(items, past, month, today):
    """`items`: as campanhas abertas que o criador vê (dicts com "c"); `past`: as encerradas da lista.
    Devolve as semanas do mês (cada dia com os pontinhos) e a legenda das campanhas que tocam o mês."""
    first = month.replace(day=1)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    rows = [(x["c"], False) for x in items] + [(c, True) for c in past]
    legend, color_of, n = [], {}, 0
    for c, ended in sorted(rows, key=lambda r: (r[0].start, r[0].end, r[0].pk)):
        if c.pk in color_of or c.end < first or c.start > last:
            continue
        color = PAST_COLOR if ended else COLORS[n % len(COLORS)]
        n += 0 if ended else 1
        color_of[c.pk] = color
        legend.append({"c": c, "color": color, "ended": ended, "start": c.start, "end": c.end})
    start = first - dt.timedelta(days=first.weekday())
    end = last + dt.timedelta(days=6 - last.weekday())
    weeks, day = [], start
    while day <= end:
        week = []
        for _ in range(7):
            dots = [x["color"] for x in legend if x["start"] <= day <= x["end"]] if first <= day <= last else []
            week.append({"date": day, "in_month": first <= day <= last, "today": day == today, "dots": dots[:4],
                         "more": max(len(dots) - 4, 0)})
            day += dt.timedelta(days=1)
        weeks.append(week)
    prev_m = (first - dt.timedelta(days=1)).replace(day=1)
    next_m = last + dt.timedelta(days=1)
    return {"weeks": weeks, "legend": legend, "weekdays": WEEKDAYS, "month": first,
            "label": f"{MONTHS_PT[first.month - 1]} de {first.year}",
            "prev": f"{prev_m:%Y-%m}", "next": f"{next_m:%Y-%m}", "is_current": first == today.replace(day=1)}
