"""Cartas colecionáveis das conquistas (passo 5.3, design escolhido pela Mariana em 26/11/2026).

Cada conquista é uma carta montada a partir de dados (número, legenda, etiqueta da trilha, recorte das ondas e, nas de
nível, o metal do grupo). Não existe imagem pronta por conquista: o componente `templates/_carta.html` com
`static/css/conquistas.css` monta a carta com quatro imagens oficiais (`static/conquistas/`). Referência visual:
`HERA\\creator-hub\\conquistas\\cartas-referencia.html` e "Conquistas - cartas colecionáveis (design).md".

Aqui ficam só o catálogo visual e as contas da carta (tamanho da letra, metal, divisas, numeral romano, recorte).
Quando cada conquista é ganha fica em `engage/achievements.py` (etapa b).
"""
import unicodedata

# Os 18 recortes das ondas (background-position com background-size 760px), na ordem do documento de design.
CROPS = [(0, 0), (-140, -225), (-280, -110), (-70, -110), (-345, 0), (-210, -225), (0, -225), (-140, 0), (-280, -225),
         (-345, -110), (-70, 0), (-210, -110), (0, -110), (-280, 0), (-140, -110), (-345, -225), (-70, -225), (-210, 0)]

CHIPS = {"comeco": "COMEÇO", "mes": "MELHOR MÊS", "casa": "TEMPO DE CASA", "ind": "INDICAÇÕES", "esp": "ESPECIAL"}
TRACK_NAMES = {"comeco": "Começo", "niveis": "Níveis", "mes": "Melhor mês", "casa": "Tempo de casa", "ind": "Indicações",
               "esp": "Conquista especial"}

# Catálogo fixo (catalogo-conquistas.json). As de nível, domínio, "N anos", "1 milhão de novo", recorde e especial
# são montadas por funções abaixo, porque o número muda. Nome = texto provisório (vai para a revisão da Mariana).
CATALOG = {
    "primeira-live": ("comeco", "Primeira LIVE com a Hera", "1ª", "LIVE", (0, 0)),
    "cinco-dias-validos": ("comeco", "5 dias válidos", "5", "DIAS VÁLIDOS", (-140, -225)),
    "contagem-14-dias": ("comeco", "Contagem dos 14 dias completa", "14", "DIAS", (-280, -110)),
    "graduacao": ("comeco", "Graduação", "80", "MIL", (-70, -110)),
    "graduacao-nivel-ouro": ("comeco", "Graduação no Nível Ouro", "150", "MIL · OURO", (-345, 0)),
    "oitenta-mil-no-mes": ("comeco", "80 mil num mês", "80", "MIL NO MÊS", (-210, -225)),
    "melhor-mes-250-mil": ("mes", "250 mil num mês", "250", "MIL", (0, 0)),
    "melhor-mes-500-mil": ("mes", "500 mil num mês", "500", "MIL", (-140, -225)),
    "melhor-mes-750-mil": ("mes", "750 mil num mês", "750", "MIL", (-280, -110)),
    "melhor-mes-1-milhao": ("mes", "1 milhão num mês", "1M", "MILHÃO", (-70, -110)),
    "melhor-mes-2-milhoes": ("mes", "2 milhões num mês", "2M", "MILHÕES", (-345, 0)),
    "melhor-mes-3-milhoes": ("mes", "3 milhões num mês", "3M", "MILHÕES", (-210, -225)),
    "um-milhao-de-novo": ("mes", "1 milhão de novo", "2×", "1 MILHÃO", (0, -225)),
    "recorde-pessoal": ("mes", "Recorde pessoal", "", "RECORDE", (-140, 0)),
    "tempo-1-mes": ("casa", "1 mês de Hera", "1", "MÊS", (-280, -225)),
    "tempo-3-meses": ("casa", "3 meses de Hera", "3", "MESES", (-345, -110)),
    "tempo-6-meses": ("casa", "6 meses de Hera", "6", "MESES", (-70, 0)),
    "tempo-1-ano": ("casa", "1 ano de Hera", "1", "ANO", (-210, -110)),
    "tempo-18-meses": ("casa", "18 meses de Hera", "18", "MESES", (0, -110)),
    "tempo-2-anos": ("casa", "2 anos de Hera", "2", "ANOS", (-280, 0)),
    "padrinho-madrinha": ("ind", "Padrinho/Madrinha", "1º", "PADRINHO/A", (-345, -225)),
    "indicacoes-5": ("ind", "5 indicações", "5", "INDICAÇÕES", (-70, -225)),
    "indicacoes-10": ("ind", "10 indicações", "10", "INDICAÇÕES", (-210, 0)),
    "indicacoes-20": ("ind", "20 indicações", "20", "INDICAÇÕES", (0, 0)),
    "indicacoes-50": ("ind", "50 indicações", "50", "INDICAÇÕES", (-140, -225)),
    "indicacoes-100": ("ind", "100 indicações", "100", "INDICAÇÕES", (-280, -110)),
}
# Recorte das cartas de nível 1 a 10 e dos dois exemplos de domínio (catálogo); o resto segue a lista CROPS.
LEVEL_CROPS = {1: (0, -225), 2: (-140, 0), 3: (-280, -225), 4: (-345, -110), 5: (-70, 0), 6: (-210, -110), 7: (0, -110),
               8: (-280, 0), 9: (-140, -110), 10: (-345, -225)}
DOMAIN_CROPS = {4: (-70, -225), 7: (-210, 0)}
YEARS_CROP_START = CROPS.index((-140, -110))  # "3 anos de Hera" no catálogo; os anos seguintes seguem a lista

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
GENDER_LABELS = {"padrinho": "PADRINHO", "madrinha": "MADRINHA"}
GENDER_NAMES = {"padrinho": "Padrinho", "madrinha": "Madrinha"}


def next_crop(previous):
    """Próximo recorte da lista, sem repetir o da conquista anterior da mesma trilha (regra do documento de design)."""
    if previous not in CROPS:
        return CROPS[0]
    return CROPS[(CROPS.index(previous) + 1) % len(CROPS)]


def num_style(num):
    """Tamanho do número pela quantidade de caracteres: até 2 = 42px, 3 = 34px, 4 = 28px (nunca mais de 4)."""
    n = len(num or "")
    return "font-size:42px" if n <= 2 else "font-size:34px" if n == 3 else "font-size:28px"


def lab_style(lab):
    """Legenda: até 6 caracteres 9px/2.5px, 7 a 10 8px/1.5px, 11 a 12 7px/1px (nunca mais de 12)."""
    n = len(lab or "")
    if n <= 6:
        return "font-size:9px;letter-spacing:2.5px"
    if n <= 10:
        return "font-size:8px;letter-spacing:1.5px"
    return "font-size:7px;letter-spacing:1px"


def _norm(txt):
    return unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode().strip().lower()


def short_diamonds(n):
    """Número curto do recorde (até 4 caracteres): 312K, 1,2M, 3M."""
    n = int(n or 0)
    if n >= 1_000_000:
        v = n / 1_000_000
        txt = f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return (txt if len(txt) <= 3 else f"{int(v)}") + "M"
    if n >= 1000:
        return f"{n // 1000}K"
    return str(n)


# ------------------------------------------------------------------ montagem da carta
def card(code, state="conquistada", num=None, lab=None, crop=None, gender=""):
    """Carta comum (não nível). `state`: conquistada, proxima ou antes (antes do app). Devolve o dicionário que o
    componente `_carta.html` desenha. `num`, `lab` e `crop` vencem o catálogo (recorde, "N anos", especial)."""
    track, name, c_num, c_lab, c_crop = CATALOG.get(code, ("esp", "", "", "", CROPS[3]))
    if code == "padrinho-madrinha":
        c_lab = GENDER_LABELS.get(gender, c_lab)
        name = GENDER_NAMES.get(gender, name)
    num = (num if num is not None else c_num)[:4]
    lab = (lab if lab is not None else c_lab)[:12]
    crop = tuple(crop) if crop else c_crop
    return {"kind": "comum", "code": code, "track": track, "name": name, "chip": CHIPS.get(track, "ESPECIAL"),
            "num": num, "lab": lab, "num_style": num_style(num), "lab_style": lab_style(lab),
            "crop": f"{crop[0]}px {crop[1]}px", "state": state}


def years_card(years, state="conquistada", crop=None):
    """N anos de Hera (3 anos em diante; 1 e 2 anos estão no catálogo)."""
    c = card("tempo-2-anos", state, num=str(years), crop=crop or CROPS[(YEARS_CROP_START + years - 3) % len(CROPS)])
    c.update({"code": f"tempo-{years}-anos", "name": f"{years} anos de Hera"})
    return c


def level_card(tier, groups, state="conquistada", domain=False, crop=None):
    """Carta de nível em metal (ou de Domínio do Nível, com as duas cartas atrás).

    `groups`: as faixas de grupo de Configurações (GroupRule: name, tier_min, tier_max). O metal vem do nome do grupo
    (Bronze, Prata, Ouro, Diamante); as divisas e o numeral romano, da posição do nível dentro do grupo."""
    g = next((g for g in groups if g.tier_min <= tier <= g.tier_max), None)
    group_name = g.name if g else ""
    metal = _norm(group_name)
    if metal not in ("bronze", "prata", "ouro", "diamante"):
        metal = "diamante" if g and g.tier_min >= 5 else "ouro" if tier >= 4 else "prata" if tier >= 2 else "bronze"
    pos = tier - g.tier_min + 1 if g else 1
    size = (g.tier_max - g.tier_min + 1) if g else 1
    frame = metal
    tint = metal
    if metal == "diamante":  # o Diamante sobe de cor a cada nível (I a VI): d5 a d10
        step = min(pos, 6) + 4
        frame, tint = f"d{step}", f"d{step}"
    chevrons = max(1, min(pos, 6))
    if crop is None:
        crop = (DOMAIN_CROPS.get(tier) if domain else LEVEL_CROPS.get(tier)) or CROPS[(tier * 7 + (5 if domain else 0)) % len(CROPS)]
    return {
        "kind": "dominio" if domain else "nivel", "code": f"{'dominio-' if domain else ''}nivel-{tier}", "track": "niveis",
        "name": f"Domínio do Nível {tier}" if domain else f"Nível {tier}", "tier": tier,
        "chip": f"DOMÍNIO · NÍVEL {tier}" if domain else f"NÍVEL {tier}",
        "group": (group_name or metal).upper(), "roman": ROMAN[pos - 1] if size > 1 and pos <= len(ROMAN) else "",
        "metal": metal, "frame": frame, "tint": tint, "facets": metal == "diamante", "sparkles": frame in ("d9", "d10"),
        # divisas: uma seta por posição no grupo, empilhadas de 7 em 7px (desenho de cartas-referencia.html)
        "chevrons": [(14 + 7 * i, 4 + 7 * i) for i in range(chevrons)], "chev_h": 18 + 7 * (chevrons - 1),
        "footer": "NÍVEL DOMINADO" if domain else "SUBIU DE NÍVEL",
        "crop": f"{crop[0]}px {crop[1]}px", "state": state,
    }
