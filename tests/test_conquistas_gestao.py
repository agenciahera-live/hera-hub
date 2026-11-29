"""Gestão das conquistas (passo 5.3, etapa e; plano da Mariana de 26/11/2026 e decisões 1 a 6 do mesmo dia).

Prêmio de cada conquista (troféu, placa, Pix de Indicações) com o pedido às sócias, endereço do troféu e da placa,
conquista especial, marco antigo e "Fora do Indique e ganhe". Números inventados (regra 11 do CLAUDE.md)."""
import datetime as dt

from django.db import DatabaseError, transaction
from django.test import TestCase
from django.urls import reverse

from core.access import assign_manager
from core.models import AgencySettings
from core.rls import as_user, set_context, system_context
from crm.models import ApprovalRequest, Award, Creator, Referral, ReferralExclusion, ShippingAddress
from data.models import MonthlyResult
from engage import achievement_admin as AA
from engage import achievements as A
from engage.models import Achievement, AchievementRequest

from . import factories as F

OUT1 = dt.date(2026, 10, 1)


def _utc(d):
    return dt.datetime.combine(d, dt.time(12), tzinfo=dt.timezone.utc)


class GestaoConquistasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        base = F.creator(cls.ag, username="base.dados.demo")  # marca o início dos dados da agência em 01/10
        F.snapshot(base, OUT1, OUT1, diamonds=0)
        cls.ua = F.user()
        cls.a = F.creator(cls.ag, username="antiga.demo", streamer_user=cls.ua)
        Creator.objects.filter(pk=cls.a.pk).update(joined_at=_utc(dt.date(2025, 1, 10)))
        cls.a.refresh_from_db()
        MonthlyResult.objects.create(creator=cls.a, month=OUT1, diamonds=520_000, source="backstage", tier=7)
        cls.g = F.user(role="gestora", ag=cls.ag)
        cls.g2 = F.user(role="gestora", ag=cls.ag)
        cls.admin = F.user(role="admin", ag=cls.ag)
        cls.fin = F.user(role="financeiro", ag=cls.ag)
        assign_manager(cls.a, cls.g)
        AgencySettings.objects.filter(agency=cls.ag).update(achievements_launch=dt.date(2026, 11, 1))
        A.compute(cls.a, today=dt.date(2026, 11, 3))
        set_context()

    def tearDown(self):
        set_context()

    def _prizes(self, c=None):
        with system_context():
            return {aw.title: aw for aw in Award.objects.filter(creator=c or self.a, achievement__isnull=False)
                    .select_related("approval", "achievement")}

    def _decide(self, ap_id, decision="aprovar"):
        self.client.force_login(self.admin)
        self.client.post(reverse("g_panel"), {"a": "decide", "approval": ap_id, "decision": decision})

    # ------------------------------------------------------------ prêmio de cada conquista
    def test_rotina_abre_os_pedidos_de_troféu_e_placa_uma_vez(self):
        with system_context():
            made = AA.ensure_prizes(self.ag)
            self.assertEqual(AA.ensure_prizes(self.ag), [])  # de novo: nada
        got = self._prizes()
        self.assertEqual(len(made), 3)
        self.assertEqual(set(got), {"Troféu Ouro", "Placa de 250 mil", "Placa de 500 mil"})
        self.assertEqual(got["Troféu Ouro"].achievement.code, "nivel-4")
        self.assertEqual(got["Placa de 500 mil"].achievement.code, "nivel-7")  # 500 mil juntou com o Nível 7
        self.assertEqual(got["Troféu Ouro"].status, "aguardando")
        self.assertIn("antes do app", got["Troféu Ouro"].approval.note)
        # o criador ainda não vê (espera as sócias)
        self.client.force_login(self.ua)
        self.assertNotContains(self.client.get(reverse("achievements")), "Troféu Ouro</b>")

    def test_trofeu_ouro_um_so_e_indicacoes_so_com_valor_em_configuracoes(self):
        with system_context():
            c = F.creator(self.ag, username="ouro.demo")
            Creator.objects.filter(pk=c.pk).update(joined_at=_utc(dt.date(2026, 10, 2)))
            c.refresh_from_db()
            MonthlyResult.objects.create(creator=c, month=OUT1, diamonds=160_000, source="backstage", tier=4)
            for n in range(5):
                r = F.creator(self.ag, username=f"indicada{n}.demo")
                Referral.objects.create(agency=self.ag, referred=r, referrer=c, status="valida", decided_at=_utc(dt.date(2026, 10, 20 + n)))
            A.compute(c, today=dt.date(2026, 11, 3))
            self.assertTrue(Achievement.objects.filter(creator=c, code="indicacoes-5").exists())
            AA.ensure_prizes(self.ag)
            got = self._prizes(c)
            self.assertEqual([t for t in got if t == "Troféu Ouro"], ["Troféu Ouro"])
            self.assertEqual(got["Troféu Ouro"].achievement.code, "graduacao-nivel-ouro")  # não envia os dois
            self.assertNotIn("Prêmio de 5 indicações", got)
            AgencySettings.objects.filter(agency=self.ag).update(achievements_referral_prizes="5:50,10:100")
            AA.ensure_prizes(self.ag)
            pix = self._prizes(c)["Prêmio de 5 indicações"]
        self.assertEqual((pix.kind, int(pix.value)), ("pix", 50))

    def test_aprovado_aparece_para_o_criador_com_endereco_e_entrega(self):
        with system_context():
            AA.ensure_prizes(self.ag)
        ouro = self._prizes()["Troféu Ouro"]
        self.client.force_login(self.ua)
        self.assertNotContains(self.client.get(reverse("profile")), "Endereço para o seu prêmio")
        self._decide(ouro.approval_id)
        self.client.force_login(self.ua)
        tela = self.client.get(reverse("achievements"))
        self.assertContains(tela, "<b>Troféu Ouro</b>", html=False)
        self.assertContains(tela, "Conquista Nível 4")
        self.assertContains(tela, "A Hera vai entregar")
        self.assertContains(self.client.get(reverse("profile")), "Endereço para o seu prêmio")
        r = self.client.post(reverse("profile"), {"a": "address", "recipient": "Antiga Demo", "cep": "01310-100", "street": "Rua Demo",
                                                  "number": "10", "district": "Centro", "city": "São Paulo", "state": "sp"}, follow=True)
        self.assertContains(r, "Endereço guardado")
        # o financeiro vê o endereço e marca o envio; a gestora não vê o endereço
        self.client.force_login(self.g)
        self.assertNotContains(self.client.get(reverse("g_awards")), "Rua Demo")
        self.client.force_login(self.fin)
        self.assertContains(self.client.get(reverse("g_awards")), "Rua Demo, 10 · Centro · São Paulo/SP · CEP 01310-100")
        self.client.post(reverse("g_awards"), {"a": "sent", "award": ouro.pk, "on": "2026-11-20"})
        self.client.force_login(self.ua)
        self.assertContains(self.client.get(reverse("achievements")), "Entregue em 20/11/2026")

    def test_gestao_marca_que_a_placa_ja_tinha_sido_entregue(self):
        with system_context():
            AA.ensure_prizes(self.ag)
        placa = self._prizes()["Placa de 250 mil"]
        self.client.force_login(self.g)
        self.client.post(reverse("g_creator_action", args=[self.a.pk]),
                         {"a": "cq_old_delivery", "award": placa.pk, "on": "2025-08-15", "next": "?tab=conquistas"})
        placa = self._prizes()["Placa de 250 mil"]
        self.assertEqual((placa.status, placa.delivered_on), ("aguardando", dt.date(2025, 8, 15)))
        self._decide(placa.approval_id)
        self.client.force_login(self.ua)
        self.assertContains(self.client.get(reverse("achievements")), "Entregue em 15/08/2025")

    # ------------------------------------------------------------ conquista especial
    def test_conquista_especial_proposta_pela_gestao_e_aprovada_pelas_socias(self):
        url = reverse("g_creator_action", args=[self.a.pk])
        self.client.force_login(self.g)
        r = self.client.post(url, {"a": "cq_special", "title": "Dois anos de 1:1", "num": "1234", "lab": "ANOS", "next": "?tab=conquistas"}, follow=True)
        self.assertContains(r, "O número da carta tem de 1 a 3 caracteres")
        r = self.client.post(url, {"a": "cq_special", "title": "Bateu a meta", "num": "2", "lab": "ANOS", "next": "?tab=conquistas"}, follow=True)
        self.assertContains(r, "O app do criador não usa")
        self.client.post(url, {"a": "cq_special", "title": "Dois anos de 1:1", "text": "Um 1:1 em todos os meses, por dois anos.",
                               "num": "2", "lab": "ANOS DE 1:1", "diamonds": "3000", "next": "?tab=conquistas"})
        with system_context():
            req = AchievementRequest.objects.select_related("approval").get(creator=self.a, kind="especial")
        self.assertEqual(req.approval.kind, "conquista")
        self.client.force_login(self.ua)
        self.assertNotContains(self.client.get(reverse("achievements")), "Dois anos de 1:1")
        self._decide(req.approval_id)
        with system_context():
            a = Achievement.objects.get(creator=self.a, track="esp")
            aw = Award.objects.select_related("approval").get(achievement=a)
        self.assertEqual((a.source, a.num, a.lab), ("especial", "2", "ANOS DE 1:1"))
        self.assertEqual((aw.kind, aw.diamonds, aw.status), ("diamantes", 3000, "a_entregar"))
        self.client.force_login(self.ua)
        tela = self.client.get(reverse("achievements"))
        self.assertContains(tela, "Dois anos de 1:1")
        self.assertContains(tela, "Um 1:1 em todos os meses, por dois anos.")
        self.assertContains(tela, "3.000 diamantes na LIVE")

    # ------------------------------------------------------------ marco antigo
    def test_marco_antigo_com_print_e_entrega_antiga(self):
        url = reverse("g_creator_action", args=[self.a.pk])
        self.client.force_login(self.g)
        r = self.client.post(url, {"a": "cq_milestone", "code": "melhor-mes-1-milhao", "month": "2026-03", "next": "?tab=conquistas"}, follow=True)
        self.assertContains(r, "Guarde o print do Backstage")
        r = self.client.post(url, {"a": "cq_milestone", "code": "melhor-mes-1-milhao", "month": "2026-10", "print_saved": "1",
                                   "next": "?tab=conquistas"}, follow=True)
        self.assertContains(r, "já vem dos dados do Backstage")
        self.client.post(url, {"a": "cq_milestone", "code": "melhor-mes-1-milhao", "month": "2026-03", "print_saved": "1",
                               "delivered_on": "2026-04-20", "next": "?tab=conquistas"})
        with system_context():
            req = AchievementRequest.objects.select_related("approval").get(creator=self.a, kind="marco")
        self._decide(req.approval_id)
        with system_context():
            a = Achievement.objects.get(creator=self.a, code="melhor-mes-1-milhao")
            aw = Award.objects.select_related("approval").get(achievement=a)
            AA.ensure_prizes(self.ag)
            self.assertEqual(Award.objects.filter(achievement=a).count(), 1)  # a rotina não abre outro pedido
        self.assertEqual((a.source, a.achieved_on, a.before_app), ("gestao", dt.date(2026, 3, 31), False))
        self.assertEqual((aw.title, aw.status, aw.delivered_on), ("Placa de 1 milhão", "entregue", dt.date(2026, 4, 20)))
        self.client.force_login(self.ua)
        tela = self.client.get(reverse("achievements"))
        self.assertContains(tela, "1 milhão num mês")
        self.assertContains(tela, "Entregue em 20/04/2026")

    # ------------------------------------------------------------ Fora do Indique e ganhe
    def test_fora_do_indique_e_ganhe_so_as_socias_com_motivo(self):
        url = reverse("g_creator_action", args=[self.a.pk])
        self.client.force_login(self.g)
        self.assertEqual(self.client.post(url, {"a": "cq_exclusion", "active": "1", "reason": "contrato"}).status_code, 403)
        self.client.force_login(self.admin)
        r = self.client.post(url, {"a": "cq_exclusion", "active": "1", "reason": "", "next": "?tab=conquistas"}, follow=True)
        self.assertContains(r, "Escreva o motivo")
        self.client.force_login(self.ua)
        self.assertEqual(self.client.get(reverse("referral")).status_code, 200)
        self.client.force_login(self.admin)
        self.client.post(url, {"a": "cq_exclusion", "active": "1", "reason": "Contrato diferenciado", "next": "?tab=conquistas"})
        self.client.force_login(self.ua)
        self.assertEqual(self.client.get(reverse("referral")).status_code, 404)
        self.assertNotContains(self.client.get("/"), 'href="/indique-e-ganhe/"')  # o atalho some do Meu progresso
        with system_context():
            r = F.creator(self.ag, username="indicada.fora.demo")
            Referral.objects.create(agency=self.ag, referred=r, referrer=self.a, status="valida", decided_at=_utc(dt.date(2026, 10, 9)))
            F.snapshot(r, OUT1, dt.date(2026, 10, 15), hours=20, valid_days=6, streams=6)
            A.compute(self.a, today=dt.date(2026, 11, 4))
            self.assertFalse(Achievement.objects.filter(creator=self.a, track="ind").exists())
        self.client.force_login(self.admin)
        tela = self.client.get(reverse("g_creator", args=[self.a.pk]) + "?tab=conquistas")
        self.assertContains(tela, "Contrato diferenciado")
        self.assertContains(tela, "Voltar para o Indique e ganhe")

    def test_aba_conquistas_da_ficha(self):
        self.client.force_login(self.g)
        tela = self.client.get(reverse("g_creator", args=[self.a.pk]) + "?tab=conquistas")
        for txt in ["Prêmios das conquistas", "Propor conquista especial", "Registrar marco antigo", "Nível 7", "Antes do app"]:
            self.assertContains(tela, txt)
        self.assertNotContains(tela, "Marcar fora do Indique e ganhe")  # só as sócias
        self.client.force_login(self.g2)  # outra carteira não abre a ficha
        self.assertIn(self.client.get(reverse("g_creator", args=[self.a.pk]) + "?tab=conquistas").status_code, (403, 404))

    # ------------------------------------------------------------ banco
    def test_banco_isola_endereco_marcacao_e_pedidos(self):
        with system_context():
            ShippingAddress.objects.create(creator=self.a, recipient="Antiga Demo", cep="01310100", street="Rua Demo", number="1",
                                           district="Centro", city="São Paulo", state="SP")
            ReferralExclusion.objects.create(creator=self.a, reason="teste")
            ap = ApprovalRequest.objects.create(agency=self.ag, creator=self.a, kind="conquista")
            AchievementRequest.objects.create(creator=self.a, kind="especial", title="x", num="1", lab="X", approval=ap)
        with as_user(self.g):  # a gestora não lê o endereço e não muda a marcação
            self.assertEqual(ShippingAddress.objects.count(), 0)
            self.assertEqual(ReferralExclusion.objects.filter(creator=self.a).update(active=False), 0)
            self.assertEqual(AchievementRequest.objects.filter(creator=self.a).count(), 1)
        with as_user(self.fin):
            self.assertEqual(ShippingAddress.objects.count(), 1)
        with as_user(self.admin):
            self.assertEqual(ReferralExclusion.objects.filter(creator=self.a).update(reason="sócia"), 1)
        with as_user(self.ua):  # o criador lê o endereço dele e a marcação (para esconder a área), mas não muda
            self.assertEqual(ShippingAddress.objects.count(), 1)
            self.assertEqual(ReferralExclusion.objects.filter(creator=self.a).update(active=False), 0)
            self.assertEqual(AchievementRequest.objects.count(), 0)
            with self.assertRaises(DatabaseError), transaction.atomic():
                AchievementRequest.objects.create(creator=self.a, kind="especial", title="y", num="1", lab="Y")
