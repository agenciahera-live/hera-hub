"""Calendário das campanhas no app (avaliação da Mariana de 02/12/2026, item 10): só as campanhas que o criador já
vê na lista (as abertas que valem para ele e as encerradas da lista), um mês por vez, sem posição nem ranking."""
import datetime as dt

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.rls import set_context, system_context
from engage.models import Campaign, CampaignParticipant
from engage.tom import verificar_tom
from web import campaign_calendar as CAL

from . import factories as F
from .test_tom import _texto_da_pagina


class _C:
    def __init__(self, pk, start, end):
        self.pk, self.start, self.end, self.name = pk, start, end, f"c{pk}"


class CalendarioTests(TestCase):
    def test_mes_de_segunda_a_domingo_com_pontinhos_e_legenda(self):
        hoje = dt.date(2026, 12, 2)
        a, b = _C(1, dt.date(2026, 11, 28), dt.date(2026, 12, 5)), _C(2, dt.date(2026, 12, 4), dt.date(2027, 1, 10))
        antiga = _C(3, dt.date(2026, 11, 20), dt.date(2026, 12, 1))
        cal = CAL.build([{"c": a}, {"c": b}], [antiga], dt.date(2026, 12, 1), hoje)
        self.assertEqual(cal["label"], "dezembro de 2026")
        self.assertEqual((cal["prev"], cal["next"]), ("2026-11", "2027-01"))
        self.assertEqual(cal["weeks"][0][0]["date"], dt.date(2026, 11, 30))  # começa na segunda
        self.assertTrue(all(len(w) == 7 for w in cal["weeks"]))
        dias = {d["date"]: d for w in cal["weeks"] for d in w}
        self.assertEqual(dias[dt.date(2026, 11, 30)]["dots"], [])  # fora do mês: sem pontinho
        self.assertEqual(len(dias[dt.date(2026, 12, 1)]["dots"]), 2)  # a e a encerrada
        self.assertEqual(len(dias[dt.date(2026, 12, 4)]["dots"]), 2)  # a e b
        self.assertEqual(len(dias[dt.date(2026, 12, 20)]["dots"]), 1)  # só b
        self.assertTrue(dias[hoje]["today"])
        cores = {x["c"].pk: x["color"] for x in cal["legend"]}
        self.assertEqual(cores[3], CAL.PAST_COLOR)
        self.assertNotEqual(cores[1], cores[2])
        # mês sem nenhuma campanha
        self.assertEqual(CAL.build([{"c": a}], [], dt.date(2027, 3, 1), hoje)["legend"], [])
        self.assertEqual(CAL.parse_month("xx", hoje), dt.date(2026, 12, 1))


class CalendarioTelaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.u1, cls.u2 = F.user(), F.user()
        cls.c1 = F.creator(cls.ag, username="um.demo", streamer_user=cls.u1)
        cls.c2 = F.creator(cls.ag, username="dois.demo", streamer_user=cls.u2)
        hoje = timezone.localdate()
        Campaign.objects.create(agency=cls.ag, name="Interna Para Todos Demo", source="interna", start=hoje,
                                end=hoje + dt.timedelta(days=5))
        so_dois = Campaign.objects.create(agency=cls.ag, name="So Do Dois Demo", source="interna", start=hoje,
                                          end=hoje + dt.timedelta(days=5))
        CampaignParticipant.objects.create(campaign=so_dois, creator=cls.c2)
        set_context()

    def tearDown(self):
        set_context()

    def test_calendario_so_com_as_campanhas_do_criador(self):
        self.client.force_login(self.u1)
        lista = self.client.get(reverse("campaigns"))
        self.assertContains(lista, "?ver=calendario")
        self.assertNotContains(lista, 'class="card compact-card camp-cal"')
        r = self.client.get(reverse("campaigns") + "?ver=calendario")
        self.assertContains(r, 'class="card compact-card camp-cal"')
        self.assertContains(r, "Interna Para Todos Demo")
        self.assertNotContains(r, "So Do Dois Demo")  # a do outro criador não aparece
        self.assertEqual(verificar_tom(_texto_da_pagina(r)), [])
        self.assertNotContains(self.client.get(reverse("campaigns")), "So Do Dois Demo")  # nem na lista (correção de 02/12)
        self.client.force_login(self.u2)
        self.assertContains(self.client.get(reverse("campaigns") + "?ver=calendario"), "So Do Dois Demo")
        self.assertContains(self.client.get(reverse("campaigns")), "So Do Dois Demo")

    def test_encerrada_com_lista_fechada_so_para_quem_estava_nela(self):
        hoje = timezone.localdate()
        with system_context():
            velha = Campaign.objects.create(agency=self.ag, name="Encerrada Do Dois Demo", source="interna",
                                            start=hoje - dt.timedelta(days=20), end=hoje - dt.timedelta(days=10))
            CampaignParticipant.objects.create(campaign=velha, creator=self.c2)
        self.client.force_login(self.u1)
        self.assertNotContains(self.client.get(reverse("campaigns")), "Encerrada Do Dois Demo")
        self.client.force_login(self.u2)
        self.assertContains(self.client.get(reverse("campaigns")), "Encerrada Do Dois Demo")

    def test_navega_entre_os_meses(self):
        self.client.force_login(self.u1)
        hoje = timezone.localdate()
        longe = (hoje.replace(day=1) + dt.timedelta(days=100)).replace(day=1)
        r = self.client.get(reverse("campaigns") + f"?ver=calendario&mes={longe:%Y-%m}")
        self.assertContains(r, "Nenhuma das suas campanhas neste mês.")
        self.assertContains(r, "Voltar para este mês")
