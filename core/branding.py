"""Marca do grupo parceiro no app dos criadores (pedido da Mariana de 03/12/2026).

O que foi combinado:
- A gestora parceira (só do grupo dela) ou uma sócia escolhe o logo do grupo e a cor principal do app.
- A cor sai de uma paleta pronta: todas testadas com texto branco nos botões (contraste de pelo menos 4,5:1).
- O logo da parceira aparece no topo do app, com "com Hera" ao lado: a marca Hera não some.
- Muda só o app dos criadores daquele grupo. Os textos continuam dizendo "Hera", e a gestão continua igual.
- O logo fica no banco (não em arquivo), porque o Railway apaga os arquivos enviados a cada versão nova.
"""
import io

from PIL import Image, UnidentifiedImageError

# (chave, nome na tela, cor). A primeira é a cor da Hera: escolher ela = app com a cor padrão.
PALETTE = [
    ("dourado", "Dourado (cor da Hera)", "#8f6519"),
    ("vinho", "Vinho", "#8e1f4a"),
    ("rosa", "Rosa", "#b0306e"),
    ("roxo", "Roxo", "#6b2fa3"),
    ("azul", "Azul", "#1f5fa8"),
    ("turquesa", "Turquesa", "#17736e"),
    ("verde", "Verde", "#2f7a3b"),
    ("laranja", "Laranja", "#a9471a"),
    ("grafite", "Grafite", "#3d3d4a"),
]
DEFAULT_COLOR = "dourado"
COLORS = {k: hexa for k, _, hexa in PALETTE}

MAX_UPLOAD = 2 * 1024 * 1024        # 2 MB
MAX_SIDE_IN = 5000                   # imagem enviada: até 5000 px de lado
LOGO_BOX = (600, 240)                # o logo guardado cabe em 600 x 240 px
FORMATS = {"PNG", "JPEG", "WEBP"}


class BrandError(Exception):
    """Mensagem pronta para mostrar na tela."""


def _rgb(hexa):
    return tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in rgb)


def _mix(hexa, other, amount):
    a, b = _rgb(hexa), _rgb(other)
    return _hex([x + (y - x) * amount for x, y in zip(a, b)])


def contrast_with_white(hexa):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(v) for v in _rgb(hexa))
    return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)


def color_vars(key):
    """As variáveis de cor do tema que a cor escolhida troca. Vazio = cor da Hera (nada muda)."""
    hexa = COLORS.get(key)
    if not hexa or key == DEFAULT_COLOR:
        return {}
    return {
        "--purple": hexa,                          # cor principal: botões, links, item marcado na barra de baixo
        "--purple-600": _mix(hexa, "#000000", 0.18),
        "--purple-100": _mix(hexa, "#ffffff", 0.86),
        "--accent-2": _mix(hexa, "#ffffff", 0.14),  # botão secundário (no tema da Hera, o dourado claro)
    }


def process_logo(upload):
    """Confere o arquivo enviado e devolve o PNG reduzido que vai para o banco."""
    if upload is None:
        raise BrandError("Escolha um arquivo de imagem.")
    if upload.size > MAX_UPLOAD:
        raise BrandError("A imagem passa de 2 MB. Envie uma versão menor.")
    try:
        im = Image.open(upload)
        fmt = im.format
        im.verify()  # confere se o arquivo é mesmo uma imagem inteira
        upload.seek(0)
        im = Image.open(upload)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise BrandError("Não deu para abrir esse arquivo como imagem. Envie PNG, JPG ou WEBP.")
    if fmt not in FORMATS:
        raise BrandError("Formato não aceito. Envie PNG, JPG ou WEBP.")
    if max(im.size) > MAX_SIDE_IN:
        raise BrandError("A imagem é grande demais (mais de 5000 px de lado).")
    im = im.convert("RGBA")
    bbox = im.getchannel("A").getbbox()  # tira a sobra transparente em volta do logo
    if bbox:
        im = im.crop(bbox)
    im.thumbnail(LOGO_BOX, Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def brand_for(creator):
    """A marca que vale no app deste criador: só de grupo parceiro (não da Hera direta) e com logo ou cor própria."""
    from django.db.models import BooleanField, ExpressionWrapper, Q

    from .models import PartnerBrand

    pg = creator.partner_group if creator.partner_group_id else None
    if pg is None or pg.is_direct:
        return None
    b = (PartnerBrand.objects.filter(partner_group=pg).select_related("partner_group").defer("logo")
         .annotate(_has_logo=ExpressionWrapper(Q(logo__isnull=False), output_field=BooleanField())).first())
    if b is None or not (b.has_logo or color_vars(b.color)):
        return None
    return b
