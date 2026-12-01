"""Cartas colecionáveis das conquistas (passo 5.3, etapa a): o componente reproduz cartas-referencia.html.

Confere as contas da carta (tamanho do número e da legenda, metal, divisas, numeral romano, recortes), os três estados,
as imagens oficiais na pasta pública e a tela de conferência só das sócias."""
import datetime as dt
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.rls import set_context, system_context
from data.models import GroupRule
from engage import achievement_cards as AC

from . import factories as F


class _G:  # faixa de grupo como em Configurações (GroupRule), sem banco
    def __init__(self, name, tier_min, tier_max):
        self.name, self.tier_min, self.tier_max = name, tier_min, tier_max


GROUPS = [_G("Bronze", 1, 1), _G("Prata", 2, 3), _G("Ouro", 4, 4), _G("Diamante", 5, 10)]


class CartaTests(SimpleTestCase):
    def test_tamanho_do_numero_e_da_legenda_pela_quantidade_de_letras(self):
        self.assertEqual(AC.card("primeira-live")["num_style"], "font-size:42px")  # 1ª
        self.assertEqual(AC.card("graduacao-nivel-ouro")["num_style"], "font-size:34px")  # 150
        self.assertEqual(AC.card("recorde-pessoal", num="312K")["num_style"], "font-size:28px")
        self.assertEqual(AC.card("primeira-live")["lab_style"], "font-size:9px;letter-spacing:2.5px")  # LIVE
        self.assertEqual(AC.card("graduacao-nivel-ouro")["lab_style"], "font-size:8px;letter-spacing:1.5px")  # MIL · OURO
        self.assertEqual(AC.card("cinco-dias-validos")["lab_style"], "font-size:7px;letter-spacing:1px")  # DIAS VÁLIDOS
        # nunca mais de 4 caracteres no número nem 12 na legenda (conquista especial)
        c = AC.card("conquista-especial", num="12345", lab="LEGENDA GRANDE DEMAIS")
        self.assertEqual((len(c["num"]), len(c["lab"])), (4, 12))

    def test_recortes_e_numero_curto_do_recorde(self):
        self.assertEqual(AC.card("cinco-dias-validos")["crop"], "-140px -225px")
        self.assertEqual(AC.next_crop((0, 0)), (-140, -225))
        self.assertEqual(AC.next_crop((-210, 0)), (0, 0))  # volta ao começo da lista
        self.assertTrue(all(x >= -350 for x, _ in AC.CROPS))
        self.assertEqual([AC.short_diamonds(n) for n in (312_400, 1_200_000, 3_000_000, 950)], ["312K", "1,2M", "3M", "950"])

    def test_carta_de_nivel_pelo_grupo(self):
        n1, n3, n4, n7, n10 = (AC.level_card(t, GROUPS) for t in (1, 3, 4, 7, 10))
        self.assertEqual((n1["metal"], n1["group"], n1["roman"], len(n1["chevrons"])), ("bronze", "BRONZE", "", 1))
        self.assertEqual((n3["metal"], n3["roman"], len(n3["chevrons"]), n3["chev_h"]), ("prata", "II", 2, 25))
        self.assertEqual((n4["metal"], n4["roman"], n4["facets"]), ("ouro", "", False))
        self.assertEqual((n7["frame"], n7["roman"], len(n7["chevrons"]), n7["facets"], n7["sparkles"]), ("d7", "III", 3, True, False))
        self.assertEqual((n10["frame"], n10["roman"], n10["sparkles"], n10["crop"]), ("d10", "VI", True, "-345px -225px"))
        dom = AC.level_card(4, GROUPS, domain=True)
        self.assertEqual((dom["kind"], dom["chip"], dom["footer"], dom["crop"]), ("dominio", "DOMÍNIO · NÍVEL 4", "NÍVEL DOMINADO", "-70px -225px"))

    def test_padrinho_ou_madrinha_pelo_perfil(self):
        self.assertEqual(AC.card("padrinho-madrinha", gender="madrinha")["lab"], "MADRINHA")
        self.assertEqual(AC.card("padrinho-madrinha", gender="padrinho")["name"], "Padrinho")
        self.assertEqual(AC.card("padrinho-madrinha")["name"], "Padrinho/Madrinha")  # sem escolha

    def test_estados_no_componente(self):
        html = render_to_string("_carta.html", {"c": AC.card("tempo-1-ano")})
        self.assertIn("HERA AGENCY", html)
        self.assertNotIn("cq-proxima", html)
        self.assertIn("cq-proxima", render_to_string("_carta.html", {"c": AC.card("tempo-1-ano", state="proxima")}))
        antes = render_to_string("_carta.html", {"c": AC.card("tempo-1-ano", state="antes")})
        self.assertIn("antes do app", antes)
        self.assertIn("cq-antes", antes)
        nivel = render_to_string("_carta.html", {"c": AC.level_card(6, GROUPS), "s": ".4"})
        self.assertIn("SUBIU DE NÍVEL", nivel)
        self.assertIn("--cq-s:.4", nivel)
        self.assertEqual(nivel.count("<path"), 2)  # Diamante II: duas divisas
        self.assertIn("cq-pilha", render_to_string("_carta.html", {"c": AC.level_card(7, GROUPS, domain=True)}))

    def test_imagens_oficiais_e_fontes_na_pasta_publica(self):
        base = Path(settings.BASE_DIR) / "static"
        for f in ("conquistas/ondas-hera.jpg", "conquistas/ramo-esq.png", "conquistas/ramo-dir.png", "conquistas/h-ouro.png",
                  "fonts/sora-800-latin.woff2", "fonts/montserrat-latin.woff2", "css/conquistas.css"):
            self.assertTrue((base / f).exists(), f)


class TelaDeConferenciaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.admin = F.user(role="admin", ag=cls.ag)
        cls.gestora = F.user(role="gestora", ag=cls.ag)
        set_context()

    def tearDown(self):
        set_context()

    def test_so_as_socias_abrem_a_conferencia_das_cartas(self):
        self.client.force_login(self.gestora)
        self.assertNotEqual(self.client.get(reverse("g_achievement_cards")).status_code, 200)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("g_achievement_cards"))
        self.assertEqual(r.status_code, 200)
        with system_context():
            max_tier = max(g.tier_max for g in GroupRule.objects.filter(agency=self.ag))
        for txt in ("conquistas.css", "Primeira LIVE com a Hera", f"NÍVEL {max_tier}", "DOMÍNIO · NÍVEL 4", "antes do app",
                    "MADRINHA", "1 ano de Hera", "312K"):
            self.assertContains(r, txt)

    def test_menu_conquistas_so_para_as_socias_e_aviso_da_estreia(self):
        link = f'href="{reverse("g_achievement_cards")}"'
        self.client.force_login(self.gestora)
        self.assertNotContains(self.client.get(reverse("g_creators")), link)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("g_creators")), link)
        self.assertContains(self.client.get(reverse("g_achievement_cards")), "ainda não estrearam")
        from core.models import AgencySettings

        with system_context():
            AgencySettings.objects.filter(agency=self.ag).update(achievements_launch=dt.date(2026, 1, 1))
        self.assertContains(self.client.get(reverse("g_achievement_cards")), "Conquistas no ar desde 01/01/2026")
