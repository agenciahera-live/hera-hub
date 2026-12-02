"""Etapa 6: login para as gestoras de Lunow e Impulse (decisões da Mariana de 02/12/2026).

1A: a gestora parceira vê o grupo inteiro dela, sem carteiras.
2A: com gestora parceira no grupo, as gestoras da Hera deixam de ver esses criadores; as sócias veem tudo.
3A: ela vê as campanhas do TikTok dos criadores dela (sem avaliar nem editar) e confirma as batalhas deles.
Fora para ela: campanhas internas, premiações, Indique e ganhe, Painel das sócias, Carteiras, Configurações e Importar.
"""
import datetime as dt

from django.db import DatabaseError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.access import assign_manager, can_edit_creator, scoped_creators
from core.models import Membership, PartnerGroup
from core.rls import as_user, set_context, system_context
from crm.models import AccessCode, Creator, Note
from engage.models import BattleRequest, Campaign

from . import factories as F


def _parceira(ag, group, **kw):
    u = F.user(**kw)
    with system_context():
        Membership.objects.create(user=u, agency=ag, role="gestor_parceira", partner_group=group)
    return u


class GestoraParceiraTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.lunow = PartnerGroup.objects.create(agency=cls.ag, name="Lunow Demo", streamer_access_enabled=True)
        cls.impulse = PartnerGroup.objects.create(agency=cls.ag, name="Impulse Demo")
        cls.hera = F.creator(cls.ag, username="hera.demo")
        cls.l1 = F.creator(cls.ag, username="lunow.um.demo", partner_group=cls.lunow)
        cls.l2 = F.creator(cls.ag, username="lunow.dois.demo", partner_group=cls.lunow)
        cls.i1 = F.creator(cls.ag, username="impulse.um.demo", partner_group=cls.impulse)
        cls.gx = F.user(role="gestora", ag=cls.ag)
        cls.admin = F.user(role="admin", ag=cls.ag)
        assign_manager(cls.hera, cls.gx)
        assign_manager(cls.l1, cls.gx)   # carteira antiga, de antes da gestora parceira
        assign_manager(cls.i1, cls.gx)   # Impulse ainda sem gestora parceira: continua com a Hera
        cls.pl = _parceira(cls.ag, cls.lunow, first_name="Lu")
        set_context()

    def tearDown(self):
        set_context()

    def _nomes(self, qs):
        return set(qs.values_list("username", flat=True))

    # ------------------------------------------------------------------ banco (RLS)
    def test_banco_parceira_ve_so_o_grupo_dela_inteiro(self):
        with as_user(self.pl):
            self.assertEqual(self._nomes(Creator.objects.all()), {"lunow.um.demo", "lunow.dois.demo"})

    def test_banco_gestora_da_hera_deixa_de_ver_o_grupo_com_gestora_parceira(self):
        with as_user(self.gx):
            self.assertEqual(self._nomes(Creator.objects.all()), {"hera.demo", "impulse.um.demo"})
        with as_user(self.admin):
            self.assertEqual(Creator.objects.count(), 4)
        # gestora parceira desativada: a carteira da Hera volta a valer
        with system_context():
            Membership.objects.filter(user=self.pl).update(active=False)
        with as_user(self.gx):
            self.assertIn("lunow.um.demo", self._nomes(Creator.objects.all()))

    def test_banco_parceira_registra_so_nos_criadores_dela(self):
        with as_user(self.pl):
            Note.objects.create(creator_id=self.l2.pk, body="nota da parceira")
            for outro in (self.hera, self.i1):
                with self.assertRaises(DatabaseError):
                    with transaction.atomic():
                        Note.objects.create(creator_id=outro.pk, body="x")
        with as_user(self.gx):  # a carteira antiga não dá mais direito de escrever
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    Note.objects.create(creator_id=self.l1.pk, body="x")

    def test_banco_parceira_le_o_codigo_de_acesso_dos_criadores_dela(self):
        from crm import first_access as FA

        with system_context():
            FA.new_code(Creator.objects.get(pk=self.l1.pk))
            FA.new_code(Creator.objects.get(pk=self.i1.pk))
        with as_user(self.pl):
            self.assertEqual(list(AccessCode.objects.values_list("creator_id", flat=True)), [self.l1.pk])
        with as_user(self.gx):
            self.assertEqual(list(AccessCode.objects.values_list("creator_id", flat=True)), [self.i1.pk])

    # ------------------------------------------------------------------ aplicação
    def test_aplicacao_espelha_o_banco(self):
        with as_user(self.pl):
            self.assertEqual(self._nomes(scoped_creators(self.pl)), {"lunow.um.demo", "lunow.dois.demo"})
            self.assertTrue(can_edit_creator(self.pl, self.l2))
            self.assertFalse(can_edit_creator(self.pl, self.i1))
        with as_user(self.gx):
            self.assertEqual(self._nomes(scoped_creators(self.gx)), {"hera.demo", "impulse.um.demo"})
            self.assertFalse(can_edit_creator(self.gx, self.l1))

    def test_quem_cuida_do_criador_do_grupo_e_a_gestora_parceira(self):
        with system_context():
            self.assertEqual(Creator.objects.get(pk=self.l1.pk).current_manager(), self.pl)
            self.assertEqual(Creator.objects.get(pk=self.i1.pk).current_manager(), self.gx)

    def test_telas_permitidas_e_barradas(self):
        self.client.force_login(self.pl)
        for name in ("g_dashboard", "g_creators", "g_onboarding", "g_graduation", "g_1a1_agenda", "g_campaigns",
                     "g_messages", "g_battles", "g_tickets"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("g_creator", args=[self.l1.pk])).status_code, 200)
        for pk in (self.hera.pk, self.i1.pk):
            self.assertEqual(self.client.get(reverse("g_creator", args=[pk])).status_code, 404)
        for name in ("g_panel", "g_portfolios", "g_app_test", "g_achievement_cards", "g_awards", "g_referrals",
                     "g_reports", "g_content", "g_imports", "g_extra_courses"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        self.assertNotEqual(self.client.get("/gestao/admin/").status_code, 200)  # Configurações

    def test_menu_e_ficha_sem_o_que_e_da_hera(self):
        self.client.force_login(self.pl)
        r = self.client.get(reverse("g_creator", args=[self.l1.pk]))
        for txt in ("Premiações", "Indicações", "Relatórios", "Painel das sócias", "Carteiras", "?tab=conquistas",
                    "dlg-carteira')", "Indicado por", "Registrar prêmio"):
            self.assertNotContains(r, txt)
        self.assertContains(r, "gestora parceira")
        self.assertContains(r, "Acesso ao app")
        # a aba Conquistas cai na visão geral
        self.assertNotContains(self.client.get(reverse("g_creator", args=[self.l1.pk]) + "?tab=conquistas"), "Prêmios das conquistas")

    def test_acoes_da_hera_barradas_na_ficha(self):
        self.client.force_login(self.pl)
        url = reverse("g_creator_action", args=[self.l1.pk])
        for a in ("award_add", "assign", "cq_special"):
            self.assertEqual(self.client.post(url, {"a": a, "manager": self.gx.pk}).status_code, 403, a)
        # o que é do método vale: nota e código de acesso
        self.client.post(url, {"a": "note", "body": "conversa boa"})
        self.client.post(reverse("g_access_code", args=[self.l1.pk]))
        with system_context():
            self.assertTrue(Note.objects.filter(creator=self.l1, author=self.pl, body="conversa boa").exists())
            self.assertTrue(AccessCode.objects.filter(creator=self.l1).exists())

    def test_cadastro_nao_mexe_na_indicacao_nem_na_recrutadora(self):
        rec = F.user(role="recrutadora", ag=self.ag)
        with system_context():
            Creator.objects.filter(pk=self.l1.pk).update(recruited_by=rec)
        self.client.force_login(self.pl)
        self.client.post(reverse("g_creator_action", args=[self.l1.pk]),
                         {"a": "profile", "track": "", "niche": "", "does_battles": "nao_sabe", "referred_by": "@hera.demo"})
        with system_context():
            c = Creator.objects.get(pk=self.l1.pk)
            self.assertEqual((c.recruited_by_id, c.referred_by_id), (rec.pk, None))

    def test_parceira_confirma_batalha_dos_criadores_dela(self):
        dia = timezone.localdate() + dt.timedelta(days=10)
        with system_context():
            b = BattleRequest.objects.create(creator=self.l1, kind="oficial", date=dia, time=dt.time(20, 0), rounds=3, status="pendente")
            outra = BattleRequest.objects.create(creator=self.i1, kind="oficial", date=dia, time=dt.time(20, 0), rounds=3, status="pendente")
        self.client.force_login(self.pl)
        self.client.post(reverse("g_battles"), {"id": b.pk, "a": "confirm", "choice": "0", "final_rounds": "3", "opponent": "@rival.demo"})
        r = self.client.post(reverse("g_battles"), {"id": outra.pk, "a": "confirm", "choice": "0", "final_rounds": "3", "opponent": "@x.demo"})
        self.assertEqual(r.status_code, 404)
        with system_context():
            self.assertEqual(BattleRequest.objects.get(pk=b.pk).status, "aprovada")
            self.assertEqual(BattleRequest.objects.get(pk=outra.pk).status, "pendente")

    def test_campanhas_so_do_tiktok_e_sem_editar(self):
        hoje = timezone.localdate()
        with system_context():
            tk = Campaign.objects.create(agency=self.ag, name="Campanha TikTok Demo", source="backstage", start=hoje,
                                         end=hoje + dt.timedelta(days=5), read_at=timezone.now())
            interna = Campaign.objects.create(agency=self.ag, name="Interna Hera Demo", source="interna", start=hoje,
                                              end=hoje + dt.timedelta(days=5))
        self.client.force_login(self.pl)
        r = self.client.get(reverse("g_campaigns"))
        self.assertContains(r, "Campanha TikTok Demo")
        self.assertNotContains(r, "Interna Hera Demo")
        self.assertEqual(self.client.get(reverse("g_campaign", args=[interna.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("g_campaigns"), {"id": tk.pk, "a": "focus"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("g_campaign_decide"), {"id": tk.pk}).status_code, 403)

    def test_carteiras_mostra_o_grupo_com_a_gestora_parceira(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("g_portfolios"))
        self.assertContains(r, "gestora parceira: Lu")
        self.assertNotContains(r, "lunow.um.demo")  # fica fora da lista de carteiras da Hera
        # mover para uma gestora da Hera não pega criador de grupo com gestora parceira
        self.client.post(reverse("g_portfolios"), {"a": "move", "target": str(self.gx.pk), "creator": [self.l2.pk]})
        with system_context():
            self.assertFalse(Creator.objects.get(pk=self.l2.pk).assignments.exists())


class CadastroDoPapelTests(TestCase):
    def setUp(self):
        set_context(system=True)
        self.ag = F.agency()
        self.lunow = PartnerGroup.objects.create(agency=self.ag, name="Lunow Demo")
        self.direta = PartnerGroup.objects.filter(agency=self.ag, is_direct=True).first() or PartnerGroup.objects.create(
            agency=self.ag, name="Não está em um grupo", is_direct=True)
        self.u = F.user()

    def tearDown(self):
        set_context()

    def _form(self, role, pg):
        from web.admin import MembershipForm

        return MembershipForm(data={"user": self.u.pk, "role": role, "partner_group": pg.pk if pg else "", "phone": "", "active": "on"},
                              instance=Membership(agency=self.ag))

    def test_gestora_parceira_precisa_do_grupo(self):
        self.assertFalse(self._form("gestor_parceira", None).is_valid())
        self.assertFalse(self._form("gestor_parceira", self.direta).is_valid())
        self.assertTrue(self._form("gestor_parceira", self.lunow).is_valid())
        self.assertFalse(self._form("gestora", self.lunow).is_valid())
        self.assertTrue(self._form("gestora", None).is_valid())
