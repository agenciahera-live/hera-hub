"""Menu da gestão por pastas (pedido da Mariana de 22/12/2026).

Os painéis ficam em destaque no topo: Painel das sócias primeiro para as sócias (e é onde elas entram), Painel de
Gestão primeiro para a gestão. O resto fica em pastas que abrem ao clicar; a pasta da página aberta já vem aberta.
Só dados fictícios.
"""
import re

from django.test import TestCase

from core.rls import set_context

from . import factories as F


def _abertas(html):
    return re.findall(r'<details class="g-group" open>\s*<summary>([^<]+)', html)


class MenuPastasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.socia = F.user(role="admin", ag=cls.ag, first_name="Sócia")
        cls.gestora = F.user(role="gestora", ag=cls.ag, first_name="Gestora")
        set_context()

    def tearDown(self):
        set_context()

    def test_socia_entra_no_painel_das_socias_e_ele_vem_primeiro(self):
        self.client.force_login(self.socia)
        self.assertRedirects(self.client.get("/"), "/gestao/painel/", fetch_redirect_response=False)
        menu = self.client.get("/gestao/painel/").content.decode("utf-8")
        ordem = [menu.index(t) for t in (">Painel das sócias<", ">Painel de Gestão<", "<summary>Recrutamento", "<summary>Criadores",
                                          "<summary>Campanhas e prêmios", "<summary>Formação", ">Relatórios<", "<summary>Administração")]
        self.assertEqual(ordem, sorted(ordem))
        self.assertEqual(_abertas(menu), [])  # no painel, todas as pastas fechadas
        for texto in (">Carteiras<", ">Convites", ">Conquistas<", ">Premiações<", ">Hera Academy<"):
            self.assertIn(texto, menu)

    def test_pasta_da_pagina_aberta_ja_vem_aberta(self):
        self.client.force_login(self.socia)
        self.assertEqual(_abertas(self.client.get("/gestao/campanhas/").content.decode("utf-8")), ["Campanhas e prêmios"])
        self.assertEqual(_abertas(self.client.get("/gestao/creators/").content.decode("utf-8")), ["Criadores"])
        self.assertEqual(_abertas(self.client.get("/gestao/leads/").content.decode("utf-8")), ["Recrutamento"])

    def test_gestora_tem_o_painel_de_gestao_primeiro_e_sem_o_das_socias(self):
        self.client.force_login(self.gestora)
        self.assertRedirects(self.client.get("/"), "/gestao/", fetch_redirect_response=False)
        menu = self.client.get("/gestao/").content.decode("utf-8")
        self.assertNotIn("Painel das sócias", menu)
        self.assertLess(menu.index(">Painel de Gestão<"), menu.index("<summary>"))
        for texto in (">Carteiras<", ">Conquistas<", ">Painel dos leads<", ">Teste do app<"):
            self.assertNotIn(texto, menu)
        self.assertIn(">Importar dados<", menu)  # a gestão importa (pasta Administração)
