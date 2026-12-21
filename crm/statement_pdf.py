"""Demonstrativo do fechamento da recrutadora em PDF (etapa 3, 21/12/2026), no molde dos PDFs que a Hera já enviava
(Fechamento_Fernanda_Souza_Nov-2026.pdf e Fechamento_Adrielly_Borba_Nov-2026_Demonstrativo.pdf): faixa rosa e
turquesa "HERA AGENCY", títulos e cabeçalhos das tabelas em azul-marinho, linhas alternadas em cinza claro, caixa
rosa do total, linha de total em rosa claro, "Sim" em verde, rodapé com a razão social, o CNPJ e a página.

Sai sempre do retrato (`RecruiterClosing.snapshot`) ou do mesmo formato calculado na hora (prévia antes do OK).
Sem CPF, RG, NIT ou endereço: o RPA é emitido fora do app.
"""
import datetime as dt
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PINK = colors.HexColor("#E4157C")
CYAN = colors.HexColor("#16B5C6")
NAVY = colors.HexColor("#1F3A5F")
GRAY_ROW = colors.HexColor("#F3F5F8")
PINK_LIGHT = colors.HexColor("#FCE4EF")
GREEN = colors.HexColor("#1E9E5A")
MUTED = colors.HexColor("#6B7280")
TEXT = colors.HexColor("#1F2937")
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]

BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13, textColor=TEXT)
SMALL = ParagraphStyle("small", parent=BASE, fontSize=8.5, leading=11, textColor=MUTED)
NOTE = ParagraphStyle("note", parent=SMALL, fontName="Helvetica-Oblique")
TITLE = ParagraphStyle("title", parent=BASE, fontName="Helvetica-Bold", fontSize=19, leading=23, textColor=NAVY)
H2 = ParagraphStyle("h2", parent=BASE, fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=NAVY, spaceBefore=10, spaceAfter=5)
H3 = ParagraphStyle("h3", parent=BASE, fontName="Helvetica-Bold", fontSize=10, leading=13, spaceBefore=8, spaceAfter=4)
CELL = ParagraphStyle("cell", parent=BASE, fontSize=8.8, leading=11)
CELL_HEAD = ParagraphStyle("cellhead", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
CELL_RIGHT = ParagraphStyle("cellright", parent=CELL, alignment=TA_RIGHT)
CELL_HEAD_RIGHT = ParagraphStyle("cellheadright", parent=CELL_HEAD, alignment=TA_RIGHT)
TOTAL_LABEL = ParagraphStyle("totlabel", parent=BASE, fontName="Helvetica-Bold", fontSize=9, textColor=colors.white)
TOTAL_VALUE = ParagraphStyle("totvalue", parent=BASE, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=colors.white)


def money(value):
    v = Decimal(str(value or "0"))
    sign = "-" if v < 0 else ""
    whole, cents = f"{abs(v):,.2f}".split(".")
    return f"{sign}R$ {whole.replace(',', '.')},{cents}"


def num(value):
    return f"{int(value):,}".replace(",", ".") if value not in (None, "") else "—"


def day(value, fmt="%d/%m/%Y"):
    if not value:
        return "—"
    d = dt.date.fromisoformat(value[:10]) if isinstance(value, str) else value
    return d.strftime(fmt)


def month_label(month_text):
    d = dt.date.fromisoformat(month_text + "-01")
    return f"{MONTHS[d.month - 1]}/{d.year}"


def pct(value):
    v = Decimal(str(value or "0")).normalize()
    return f"{v:f}".replace(".", ",") + "%"


def esc(text):
    return escape(str(text or ""))


def yes(flag):
    return f'<font color="#1E9E5A"><b>Sim</b></font>' if flag else '<font color="#6B7280">Não</font>'


def table(header, rows, widths, total=None, right=()):
    data = [[Paragraph(h, CELL_HEAD_RIGHT if i in right else CELL_HEAD) for i, h in enumerate(header)]]
    for row in rows:
        data.append([Paragraph(str(c), CELL_RIGHT if i in right else CELL) for i, c in enumerate(row)])
    if total:
        data.append([Paragraph(f"<b>{c}</b>", CELL_RIGHT if i in right else CELL) for i, c in enumerate(total)])
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#E5E7EB"))]
    for i in range(1, len(data)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), GRAY_ROW))
    if total:
        style.append(("BACKGROUND", (0, len(data) - 1), (-1, len(data) - 1), PINK_LIGHT))
    t.setStyle(TableStyle(style))
    return t


def render(snap, issued_on=None, draft=False):
    """PDF (bytes) do demonstrativo a partir do retrato do OK (ou da prévia, com `draft=True`)."""
    issued_on = issued_on or dt.date.today()
    buf = BytesIO()
    footer = " · ".join(x for x in [snap.get("legal_name"), f"CNPJ {snap['legal_cnpj']}" if snap.get("legal_cnpj") else "",
                                    "Documento de apuração de remuneração variável"] if x)

    def on_page(canvas, doc):
        w, h = A4
        canvas.saveState()
        canvas.setFillColor(PINK)
        canvas.rect(0, h - 1.0 * cm, w * 0.35, 1.0 * cm, stroke=0, fill=1)
        canvas.setFillColor(CYAN)
        canvas.rect(w * 0.35, h - 1.0 * cm, w * 0.65, 1.0 * cm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(2 * cm, h - 0.62 * cm, "HERA AGENCY")
        if draft:
            canvas.drawRightString(w - 2 * cm, h - 0.62 * cm, "PRÉVIA · AINDA SEM O OK DAS SÓCIAS")
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(2 * cm, 1.2 * cm, footer)
        canvas.drawRightString(w - 2 * cm, 1.2 * cm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                            title=f"Fechamento {snap['statement_name']} {snap['month']}", author=snap.get("legal_name") or "Hera")
    rpa = snap["kind"] == "rpa"
    mlabel = month_label(snap["month"])
    end = dt.date.fromisoformat(snap["end"])
    start = end.replace(day=1)
    story = [Paragraph("Fechamento de Remuneração – Recrutadora de Talentos", TITLE), Spacer(1, 4)]
    story.append(Paragraph(f"Contratada: <b>{esc(snap['statement_name'])}</b> · "
                           f"{'contribuinte individual (RPA)' if rpa else 'MEI (nota fiscal)'}", SMALL))
    if snap.get("contract_text"):
        story.append(Paragraph(esc(snap["contract_text"]), SMALL))
    story.append(Paragraph(f"Período de apuração: <b>{mlabel}</b> ({start:%d/%m} a {end:%d/%m/%Y}) · Emitido em {issued_on:%d/%m/%Y}", SMALL))
    story.append(Spacer(1, 10))

    # ---- caixa do mês
    parts = [f"Fixo {money(snap['fixed'])}", f"C1 {money(snap['c1'])}", f"C2 {money(snap['c2'])}", f"C3 {money(snap['c3'])}"]
    extra = sum(Decimal(x["value"]) for x in snap["adjustments"]) + sum(Decimal(x["value"]) for x in snap["compensations"])
    if extra:
        parts.append(f"Ajustes {money(extra)}")
    if rpa:
        summary = f"Bruto {money(snap['gross'])} · INSS {money(snap['inss'])} · IRRF " + \
                  (money(snap["irrf"]) if Decimal(snap["irrf"]) else "isento") + \
                  (f" · ISS {money(snap['iss'])}" if Decimal(snap["iss"]) else "")
    else:
        summary = " · ".join(parts)
    box = Table([[Paragraph(f"<b>{mlabel.capitalize()}</b><br/><br/>{summary}", BASE),
                  Paragraph(("VALOR LÍQUIDO A RECEBER" if rpa else "TOTAL A PAGAR") + "<br/><br/>", TOTAL_LABEL)],
                 ["", Paragraph(money(snap["net"]), TOTAL_VALUE)]], colWidths=[11 * cm, 6 * cm])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 1), GRAY_ROW), ("BACKGROUND", (1, 0), (1, 1), PINK),
                             ("SPAN", (0, 0), (0, 1)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 8),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story += [box, Spacer(1, 6)]

    # ---- como o cálculo foi feito
    rule = snap["rule"]
    fixed_txt = f"R$ {money(snap['fixed_full'])[3:]} por mês."
    if snap.get("fraction"):
        fixed_txt += f" Em {mlabel}, proporcional ao início em {day(snap['start_on'])}: {money(snap['fixed_full'])} × {snap['fraction']} dias = {money(snap['fixed'])}."
    who = f" (convite de {esc(snap['invite_email'])})" if snap.get("invite_email") else ""
    story += [Paragraph("Como o cálculo foi feito", H2),
              Paragraph(f"Os dados foram extraídos do TikTok LIVE Backstage da Hera, considerando os criadores registrados por você{who}. "
                        "Datas em UTC, como no Backstage.", BASE),
              Paragraph(f"• <b>Fixo:</b> {fixed_txt}", BASE),
              Paragraph(f"• <b>Comissão 1 – Primeira LIVE:</b> por criador recrutado que entrou no mês e fez a primeira LIVE no mesmo mês, "
                        f"por faixa marginal conforme a ordem da primeira LIVE: do 1º ao {rule['c1_free_until']}º, R$ 0,00; "
                        f"do {rule['c1_free_until'] + 1}º ao {rule['c1_mid_until']}º, {money(rule['c1_mid_value'])}; "
                        f"do {rule['c1_mid_until'] + 1}º em diante, {money(rule['c1_high_value'])}.", BASE),
              Paragraph(f"• <b>Comissão 2 – Criador ativo:</b> {money(rule['c2_value'])}, uma única vez, por criador “Qualificado” no "
                        "indicador “Taxa de início de LIVE qualificada de 14 dias” do Backstage (no mínimo 5 dias válidos de LIVE, de pelo "
                        "menos 1 hora cada, nos 14 dias seguintes à entrada), paga no mês em que o Backstage avalia o criador.", BASE),
              Paragraph(f"• <b>Comissão 3 – Graduação:</b> {money(rule['c3_value'])}, uma única vez, por criador que atingir "
                        f"{num(rule['c3_diamonds'])} diamantes dentro de um mesmo mês, desde que esse mês esteja dentro dos "
                        f"{rule['c3_window_days']} dias contados da entrada. Diamantes de meses diferentes não são somados.", BASE)]

    # ---- componentes
    c1_calc = f"{snap['c1_n']} criador(es) fizeram a 1ª LIVE no mês"
    if snap["c1_n"] > rule["c1_free_until"]:
        mid = max(0, min(snap["c1_n"], rule["c1_mid_until"]) - rule["c1_free_until"])
        high = max(0, snap["c1_n"] - rule["c1_mid_until"])
        c1_calc += f": {mid} × {money(rule['c1_mid_value'])}" + (f" + {high} × {money(rule['c1_high_value'])}" if high else "")
    else:
        c1_calc += f" (todos na faixa do 1º ao {rule['c1_free_until']}º)"
    rows = [["Fixo mensal", f"{money(snap['fixed_full'])} × {snap['fraction']}" if snap.get("fraction") else "Parcela fixa", money(snap["fixed"])],
            ["Comissão 1 – 1ª LIVE", c1_calc, money(snap["c1"])],
            ["Comissão 2 – Criador ativo", f"{len(snap['c2_lines'])} criador(es) qualificado(s) × {money(rule['c2_value'])}", money(snap["c2"])],
            ["Comissão 3 – Graduação", f"{len(snap['c3_lines'])} criador(es) com {num(rule['c3_diamonds'])} diamantes num mês" if snap["c3_lines"]
             else "Nenhum criador atingiu o marco no período", money(snap["c3"])]]
    rows += [[esc(a["label"]), esc(a.get("calc") or ""), money(a["value"])] for a in snap["adjustments"]]
    rows += [[esc(c["label"]), "Correção de mês já fechado", money(c["value"])] for c in snap["compensations"]]
    story += [Paragraph(mlabel.capitalize(), H2),
              table(["Componente", "Cálculo", "Valor"], rows, [5 * cm, 8.5 * cm, 3.5 * cm],
                    total=["Valor bruto" if rpa else f"Total {mlabel}", "", money(snap["gross"])], right=(2,))]

    # ---- recrutas do mês
    rt = snap.get("recruits_table") or []
    head = Paragraph(f"Criadores recrutados em {mlabel}", H3)
    if rt:
        story.append(KeepTogether([head, table(["#", "Criador", "Entrada", "1ª LIVE no mês", "LIVEs", "Dias válidos", "Diamantes", "80K"],
                           [[i, esc(r["username"]) + (" †" if r.get("dagger") else ""), day(r["joined"]), yes(r["first_live"]),
                             num(r["lives"]), num(r["valid_days"]), num(r["diamonds"]), yes(r["c3"])] for i, r in enumerate(rt, start=1)],
                           [0.8 * cm, 4.4 * cm, 2.2 * cm, 2.1 * cm, 1.4 * cm, 1.8 * cm, 2.3 * cm, 2 * cm], right=(4, 5, 6))]))
    else:
        story += [head, Paragraph("Nenhum criador registrado por você entrou na agência neste mês.", SMALL)]

    # ---- avaliados (comissão 2)
    ev = snap.get("evaluated") or []
    c2_ids = {x["tiktok_id"] for x in snap["c2_lines"]}
    head = Paragraph(f"Avaliados em {mlabel} pelo Backstage (comissão 2)", H3)
    if ev:
        story.append(KeepTogether([head, table(["#", "Criador", "Entrada", "Dias válidos em 14 dias", "Qualificado", "Paga neste mês"],
                           [[i, esc(e["username"]) + (" †" if e.get("dagger") else ""), day(e["joined"]), num(e["valid_days_14d"]),
                             yes(e["qualified"]), yes(e["tiktok_id"] in c2_ids)] for i, e in enumerate(ev, start=1)],
                           [0.8 * cm, 5 * cm, 2.4 * cm, 3.3 * cm, 2.6 * cm, 2.9 * cm], right=(3,))]))
    else:
        story += [head, Paragraph("Nenhum criador seu foi avaliado neste mês.", SMALL)]
    manual = [x for x in snap["c2_lines"] + snap["c3_lines"] if x.get("manual")]
    for x in manual:
        story.append(Paragraph(f"Lançado pelas sócias: {esc(x['username'] or x['tiktok_id'])} ({money(x['value'])}): {esc(x['manual'])}.", NOTE))
    if snap["c3_lines"]:
        story.append(Paragraph("Graduação no mês (comissão 3)", H3))
        story.append(table(["Criador", "Entrada", "Diamantes no mês", "Valor"],
                           [[esc(x["username"] or x["tiktok_id"]), day(x.get("joined")), num(x.get("diamonds")), money(x["value"])]
                            for x in snap["c3_lines"]], [6 * cm, 3 * cm, 4 * cm, 4 * cm], right=(2, 3)))
    for n in snap.get("notes") or []:
        story.append(Paragraph(esc(n), NOTE))
    for x in snap.get("excluded") or []:
        story.append(Paragraph(f"Excluído pelas sócias neste mês: {esc(x['username'] or x['tiktok_id'])}, da {esc(x['label'])}: "
                               f"{esc(x['reason'])}.", NOTE))
    if any(r.get("dagger") for r in rt) or any(e.get("dagger") for e in ev):
        story.append(Paragraph("† Convite registrado pela conta principal da Hera e confirmado pelas sócias como recrutamento seu.", NOTE))

    # ---- retenções (RPA) e condições
    if rpa:
        iss_txt = money(snap["iss"]) if Decimal(snap["iss"]) else "Não retido"
        story.append(KeepTogether([
            Paragraph("Retenções", H2),
            table(["Discriminação", "Base de cálculo", "Alíquota", "Valor"],
                  [["(=) Valor bruto dos serviços", "", "", money(snap["gross"])],
                   ["(–) INSS – contribuinte individual", money(snap["inss_base"]), pct(snap['tax'].get('inss_rate')), money(snap["inss"])],
                   ["(–) IRRF", money(snap["irrf_base"]), "–", money(snap["irrf"]) if Decimal(snap["irrf"]) else "Isento"],
                   ["(–) ISS", money(snap["gross"]) if Decimal(snap["iss"]) else "–", pct(snap['iss_rate']) if Decimal(snap["iss"]) else "–", iss_txt]],
                  [7 * cm, 3.5 * cm, 2.5 * cm, 4 * cm], total=["(=) Valor líquido a receber", "", "", money(snap["net"])], right=(1, 3)),
        ]))
    terms = snap.get("payment_terms") or []
    if not terms:
        terms = (["Pagamento até o dia 20 do mês seguinte à apuração, mediante assinatura do RPA, com as retenções acima."] if rpa else
                 [f"Pagamento até o dia 20 do mês seguinte à apuração, condicionado à emissão da nota fiscal do MEI no valor total de {money(snap['net'])}."])
    story.append(KeepTogether([Paragraph("Condições de pagamento", H2)] + [Paragraph(f"• {esc(t)}", BASE) for t in terms]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"Fonte dos dados: TikTok LIVE Backstage (Gerenciar criadores, Dados do criador e Atividade do criador), "
                           f"período de {start:%d/%m} a {end:%d/%m/%Y} (UTC).", NOTE))
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()
