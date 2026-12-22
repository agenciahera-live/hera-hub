"""Campanhas encerradas e prêmios (decisões da Mariana de 22/12/2026). Dados inventados (sufixo .demo).

1. A rotina diária apaga a campanha encerrada há mais de 60 dias; o prêmio fica, com o nome da campanha. A leitura
   ignora campanha tão antiga (senão ela voltaria no dia seguinte).
2. Na tela Premiações, quem ficou na faixa premiada de uma Campanha da Agência encerrada e ainda não tem prêmio
   registrado aparece para registrar com um clique (vai para a aprovação das sócias).
3. Prêmio do tipo "Outro" (brinde, produto), com valor opcional.
"""
import datetime as dt
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.access import assign_manager
from core.rls import set_context, system_context
from crm import awards
from crm.models import Award, Creator
from engage import campaigns as R
from engage.models import Campaign, CampaignParticipant, CampaignPosition
from web import services as S

from . import factories as F


class CampanhasEncerradasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.a = F.creator(cls.ag, username="primeira.demo")
        cls.b = F.creator(cls.ag, username="outra.carteira.demo")
        cls.c = F.creator(cls.ag, username="terceira.demo")
        cls.gx = F.user(role="gestora", ag=cls.ag)
        cls.gy = F.user(role="gestora", ag=cls.ag)
        cls.admin = F.user(role="admin", ag=cls.ag)
        assign_manager(cls.a, cls.gx)
        assign_manager(cls.c, cls.gx)
        assign_manager(cls.b, cls.gy)
        set_context()

    def tearDown(self):
        set_context()

    def _camp(self, name, end, **kw):
        kw.setdefault("backstage_tab", "agencia")
        return Campaign.objects.create(agency=self.ag, name=name, source="backstage", start=end - dt.timedelta(days=10), end=end,
                                       read_at=timezone.now(), rules="", **kw)

    # ------------------------------------------------------------------ 1. limpeza
    def test_rotina_apaga_a_encerrada_ha_mais_de_60_dias_e_o_premio_fica(self):
        hoje = timezone.localdate()
        with system_context():
            velha = self._camp("Velha Demo", hoje - dt.timedelta(days=61))
            limite = self._camp("No Limite Demo", hoje - dt.timedelta(days=60))
            CampaignParticipant.objects.create(campaign=velha, creator=self.a, status="encerrada", from_backstage=True)
            CampaignPosition.objects.create(campaign=velha, creator=self.a, position=1, read_at=timezone.now())
            premio = Award.objects.create(agency=self.ag, creator=self.a, campaign=velha, title="1º lugar", kind="diamantes",
                                          diamonds=1000, won_on=velha.end)
            self.assertEqual(R.delete_old_ended(self.ag, hoje), 1)
            self.assertFalse(Campaign.objects.filter(pk=velha.pk).exists())
            self.assertTrue(Campaign.objects.filter(pk=limite.pk).exists())  # 60 dias certinho ainda fica
            self.assertFalse(CampaignParticipant.objects.filter(campaign_id=velha.pk).exists())
            premio.refresh_from_db()
            self.assertEqual((premio.campaign_id, premio.where), (None, "Velha Demo"))
            self.assertEqual(R.delete_old_ended(self.ag, hoje), 0)

    def test_leitura_ignora_campanha_encerrada_ha_mais_de_60_dias(self):
        hoje = timezone.localdate()
        fim = hoje - dt.timedelta(days=61)
        payload = {"campanhas": [{"id": "990001", "nome": "Antiga Demo", "inicio": (fim - dt.timedelta(days=5)).isoformat(),
                                  "fim": fim.isoformat(), "aba": "agencia"},
                                 {"id": "990002", "nome": "Recente Demo", "inicio": (hoje - dt.timedelta(days=20)).isoformat(),
                                  "fim": (hoje - dt.timedelta(days=10)).isoformat(), "aba": "agencia"}],
                   "criadores": [{"campanha": "990001", "usuario": "@primeira.demo", "situacao": "encerrada"},
                                 {"campanha": "990002", "usuario": "@primeira.demo", "situacao": "encerrada"}]}
        with system_context():
            out = R.receive_reading(self.ag, payload)
            self.assertEqual((out["antigas_ignoradas"], out["campanhas_novas"]), (1, 1))
            self.assertFalse(Campaign.objects.filter(backstage_key="990001").exists())
            self.assertTrue(CampaignParticipant.objects.filter(campaign__backstage_key="990002", creator=self.a).exists())

    # ------------------------------------------------------------------ 2. faixa premiada
    def test_faixa_premiada_registra_com_um_clique(self):
        hoje = timezone.localdate()
        with system_context():
            ag_camp = self._camp("Novatos Decolando Demo", hoje - dt.timedelta(days=3), prize_until=2, prizes="1º: 10 mil diamantes")
            aberta = self._camp("Ainda Aberta Demo", hoje + dt.timedelta(days=3), prize_until=2)
            tiktok = self._camp("Duelo TikTok Demo", hoje - dt.timedelta(days=3), prize_until=5, backstage_tab="plataforma")
            for camp in (ag_camp, aberta, tiktok):
                CampaignPosition.objects.create(campaign=camp, creator=self.a, position=1, points=900, read_at=timezone.now())
            CampaignPosition.objects.create(campaign=ag_camp, creator=self.b, position=2, read_at=timezone.now())
            CampaignPosition.objects.create(campaign=ag_camp, creator=self.c, position=3, read_at=timezone.now())
        self.client.force_login(self.gx)
        r = self.client.get(reverse("g_awards"))
        self.assertContains(r, "Na faixa premiada, sem prêmio registrado")
        self.assertContains(r, "@primeira.demo")
        self.assertContains(r, "Novatos Decolando Demo")
        self.assertNotContains(r, "Ainda Aberta Demo")  # ainda não acabou
        self.assertNotContains(r, "Duelo TikTok Demo")  # o prêmio do TikTok vem do TikTok
        self.assertNotContains(r, "@terceira.demo")  # 3º, a campanha premia até o 2º
        self.assertNotContains(r, "@outra.carteira.demo")  # de outra carteira
        # outra carteira: a gestora não registra pelo endereço (o banco nem mostra o criador a ela)
        r = self.client.post(reverse("g_awards"), {"a": "zone", "creator": self.b.pk, "campaign": ag_camp.pk, "title": "2º lugar",
                                                   "kind": "diamantes", "diamonds": "500"})
        self.assertIn(r.status_code, (403, 404))
        with system_context():
            self.assertFalse(Award.objects.filter(creator=self.b).exists())
        r = self.client.post(reverse("g_awards"), {"a": "zone", "creator": self.a.pk, "campaign": ag_camp.pk, "title": "1º lugar",
                                                   "kind": "diamantes", "diamonds": "10000"}, follow=True)
        self.assertContains(r, "Prêmio de @primeira.demo registrado")
        with system_context():
            aw = Award.objects.select_related("approval").get(creator=self.a, campaign=ag_camp)
        self.assertEqual((aw.status, aw.won_on, aw.diamonds, aw.where), ("aguardando", ag_camp.end, 10000, "Novatos Decolando Demo"))
        self.assertContains(self.client.get(reverse("g_awards")), "Ninguém agora.")  # saiu da faixa
        self.assertEqual(R.prize_zone(self.ag, [self.a.pk, self.c.pk]), [])

    # ------------------------------------------------------------------ 3. tipo "Outro"
    def test_premio_outro_brinde_com_valor_opcional(self):
        hoje = timezone.localdate()
        with system_context():
            sem_valor = awards.register(self.a, self.gx, "1º lugar · kit de iluminação", "outro", hoje, campaign_name="Relâmpago Demo")
            com_valor = awards.register(self.a, self.gx, "Caneca Hera", "outro", hoje, campaign_name="Relâmpago Demo", value="45,90")
        self.assertEqual((sem_valor.value, sem_valor.diamonds, sem_valor.prize_label), (None, None, "Brinde ou produto"))
        self.assertEqual(com_valor.value, Decimal("45.90"))
        self.client.force_login(self.admin)
        for aw in (sem_valor, com_valor):
            self.client.post(reverse("g_panel"), {"a": "decide", "approval": aw.approval_id, "decision": "aprovar"})
        with system_context():
            fila = [i for i in S.action_queue(Creator.objects.filter(pk=self.a.pk), self.ag, raw=True) if i.code == "premiacao_outro"]
        self.assertEqual(len(fila), 2)
        self.assertIn("kit de iluminação", " ".join(i.title for i in fila))
        r = self.client.get(reverse("g_awards"))
        self.assertContains(r, "Combine a entrega")
        self.assertContains(r, "R$ 45,9")  # custo por campanha, coluna Outros
        self.client.force_login(self.gx)
        self.client.post(reverse("g_creator_action", args=[self.a.pk]), {"a": "award_delivered", "award": sem_valor.pk, "on": f"{hoje:%Y-%m-%d}"})
        with system_context():
            sem_valor.refresh_from_db()
        self.assertEqual(sem_valor.delivered_on, hoje)
        self.assertContains(self.client.get(reverse("g_creator", args=[self.a.pk])), "entregue em")
