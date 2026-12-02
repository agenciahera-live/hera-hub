"""Ajustes do app do criador pedidos pela Mariana na avaliação de 02/12/2026 (itens 1, 5, 6-A, 7, 8, 14 e 15).

Os itens 2 (sem "Do meu jeito"), 4-A (sem "Marquei como assistida") e 13 (idiomas acima das aulas) têm os testes em
test_meu_plano.py, test_aula_progresso.py e test_academy.py.
"""
import re

from django.test import TestCase
from django.urls import reverse

from core.models import PartnerGroup
from core.rls import set_context, system_context
from engage.models import Announcement, Notification, PartnerOffer
from engage.services import publish_announcement

from . import factories as F


class AjustesAppCriadorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.u = F.user()
        cls.c = F.creator(cls.ag, username="hera.direta.demo", streamer_user=cls.u)
        lunow = PartnerGroup.objects.create(agency=cls.ag, name="Lunow Demo", streamer_access_enabled=True)
        cls.up = F.user()
        cls.cp = F.creator(cls.ag, username="lunow.demo", streamer_user=cls.up, partner_group=lunow)
        PartnerOffer.objects.filter(agency=cls.ag).delete()
        set_context()

    def tearDown(self):
        set_context()

    def _nav(self, html):
        return html[html.index('class="nav-bottom"'):]

    def test_barra_de_baixo_indique_no_lugar_de_batalhas(self):
        self.client.force_login(self.u)
        nav = self._nav(self.client.get(reverse("home")).content.decode())
        self.assertIn(reverse("referral"), nav)
        self.assertNotIn(reverse("battles"), nav)
        # quem não tem o programa (grupo parceiro) continua com Batalhas
        self.client.force_login(self.up)
        nav = self._nav(self.client.get(reverse("home")).content.decode())
        self.assertIn(reverse("battles"), nav)
        self.assertNotIn(reverse("referral"), nav)
        # Batalhas continua no Perfil
        self.client.force_login(self.u)
        self.assertContains(self.client.get(reverse("profile")), reverse("battles"))

    def test_beneficios_so_com_beneficio_ativo_e_avisos_pelo_sininho(self):
        self.client.force_login(self.u)
        home = self.client.get(reverse("home")).content.decode()
        self.assertNotIn(reverse("offers"), home)
        self.assertNotIn("📣 Avisos", home)  # 6-A: o aviso chega pelo sininho
        self.assertNotContains(self.client.get(reverse("profile")), reverse("offers"))
        self.assertContains(self.client.get(reverse("profile")), reverse("announcements"))  # histórico no Perfil
        with system_context():
            PartnerOffer.objects.create(agency=self.ag, brand="Marca Demo", title="10% em ring light", category="iluminacao")
        self.assertContains(self.client.get(reverse("home")), reverse("offers"))
        self.assertContains(self.client.get(reverse("profile")), reverse("offers"))

    def test_aviso_no_sininho_abre_o_aviso_completo(self):
        with system_context():
            a = Announcement.objects.create(agency=self.ag, title="Aviso demo", body="Texto completo do aviso. " * 20)
            publish_announcement(a)
        self.client.force_login(self.u)
        r = self.client.get(reverse("notifications"))
        self.assertContains(r, f'href="/avisos/#aviso-{a.pk}"')
        self.assertContains(r, "ler o aviso completo")
        self.assertContains(self.client.get(reverse("announcements")), f'id="aviso-{a.pk}"')
        with system_context():
            self.assertEqual(Notification.objects.filter(user=self.u, kind="aviso").count(), 1)

    def test_nenhum_comentario_de_modelo_em_duas_linhas(self):
        """No Django, {# ... #} vale só numa linha: em duas, o texto do comentário aparece na tela (achado em 02/12/2026,
        na ficha da gestão). Comentário longo usa {% comment %}."""
        from pathlib import Path

        from django.conf import settings

        bad = []
        for f in (Path(settings.BASE_DIR) / "templates").rglob("*.html"):
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if "{#" in line and "#}" not in line[line.index("{#"):]:
                    bad.append(f"{f.name}:{n}")
        self.assertEqual(bad, [])

    def test_um_botao_so_para_pedir_batalha_e_datas_lado_a_lado(self):
        self.client.force_login(self.up)  # com Batalhas na barra de baixo
        html = self.client.get(reverse("battles")).content.decode()
        page = html[:html.index('class="nav-bottom"')]
        self.assertEqual(len(re.findall(re.escape(f'href="{reverse("battle_new")}"'), page)), 1)
        self.assertContains(self.client.get(reverse("battle_new")), 'class="grid-2 dates"')
