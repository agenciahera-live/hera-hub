"""Carteira automática (decisões da Mariana de 01/12/2026: 1A, 2A, 3B).

- Criador novo da Hera entra direto na carteira da gestora padrão (Configurações da agência).
- Grupo parceiro marcado "fica fora da carteira automática" (Lunow, Impulse) não entra; grupo novo sem a marca entra (3B).
- Só criador novo: quem já estava no app sem carteira continua sem (1A).
- A gestora padrão pode passar um criador da carteira dela para outra gestora, na ficha (2A); as outras gestoras não.
"""
import importlib

from django.apps import apps
from django.test import TestCase
from django.urls import reverse

from core.access import assign_manager
from core.models import AgencySettings, Membership, PartnerGroup
from core.rls import set_context, system_context
from crm.models import Creator, PortfolioAssignment
from data import importer

from . import factories as F
from .test_import import row, xlsx

NOME = "Dados do criador 2026_05_20 10_05 UTC+0.xlsx"


def _gestora(c):
    with system_context():
        m = Creator.objects.get(pk=c.pk).current_manager()
        return m.pk if m else None


class ImportacaoTests(TestCase):
    def setUp(self):
        set_context(system=True)
        self.ag = F.agency()
        self.ana = F.user(role="gestora", ag=self.ag, first_name="Ana")
        self.lunow = PartnerGroup.objects.create(agency=self.ag, name="Lunow Demo", outside_auto_portfolio=True)
        AgencySettings.objects.filter(agency=self.ag).update(default_manager=self.ana)

    def tearDown(self):
        set_context()

    def _import(self, rows, name=NOME):
        b = importer.create_preview(self.ag, xlsx(rows), name)
        importer.commit(b)
        return b

    def _novos(self):
        return [
            row(),  # Hera direta ("Não está em um grupo")
            row(**{"ID do criador": "7300000000000000002", "Nome do criador": "lunow.demo", "Grupo": "Lunow Demo"}),
            row(**{"ID do criador": "7300000000000000003", "Nome do criador": "rede.nova.demo", "Grupo": "Rede Nova Demo"}),
        ]

    def test_hera_e_grupo_novo_entram_na_carteira_da_gestora_padrao(self):
        self._import(self._novos())
        hera = Creator.objects.get(username="luna.demo")
        self.assertEqual(_gestora(hera), self.ana.pk)
        pa = PortfolioAssignment.objects.get(creator=hera)
        self.assertTrue(pa.automatic)
        self.assertIsNone(pa.assigned_by)
        self.assertEqual(_gestora(Creator.objects.get(username="rede.nova.demo")), self.ana.pk)  # 3B: grupo novo entra

    def test_grupo_marcado_fica_fora(self):
        self._import(self._novos())
        self.assertIsNone(_gestora(Creator.objects.get(username="lunow.demo")))
        self.assertFalse(PortfolioAssignment.objects.filter(creator__username="lunow.demo").exists())

    def test_sem_gestora_padrao_ninguem_entra_em_carteira(self):
        AgencySettings.objects.filter(agency=self.ag).update(default_manager=None)
        self._import(self._novos())
        self.assertEqual(PortfolioAssignment.objects.count(), 0)

    def test_gestora_padrao_inativa_nao_recebe(self):
        Membership.objects.filter(user=self.ana).update(active=False)
        self._import(self._novos())
        self.assertEqual(PortfolioAssignment.objects.count(), 0)

    def test_quem_ja_estava_sem_carteira_continua_sem(self):
        AgencySettings.objects.filter(agency=self.ag).update(default_manager=None)
        self._import([row()])
        AgencySettings.objects.filter(agency=self.ag).update(default_manager=self.ana)
        self._import([row(**{"Diamantes": "500000"})], "Dados do criador 2026_05_20 18_00 UTC+0.xlsx")
        self.assertIsNone(_gestora(Creator.objects.get()))  # 1A: só os novos

    def test_escolha_das_socias_nao_e_desfeita(self):
        bia = F.user(role="gestora", ag=self.ag, first_name="Bia")
        self._import([row()])
        c = Creator.objects.get()
        assign_manager(c, bia)
        self._import([row(**{"Diamantes": "500000"})], "Dados do criador 2026_05_20 18_00 UTC+0.xlsx")
        self.assertEqual(_gestora(c), bia.pk)

    def test_desfazer_a_importacao_apaga_a_carteira_junto(self):
        b = self._import([row()])
        importer.revert(b)
        self.assertEqual(Creator.objects.count(), 0)
        self.assertEqual(PortfolioAssignment.objects.count(), 0)

    def test_migracao_marca_lunow_e_impulse(self):
        outros = [PartnerGroup.objects.create(agency=self.ag, name=n) for n in ("IMPULSE Agency", "LUNOW", "Outra Rede")]
        mig = importlib.import_module("core.migrations.0020_carteira_automatica")
        mig.mark_partners(apps, None)
        marcados = set(PartnerGroup.objects.filter(pk__in=[g.pk for g in outros], outside_auto_portfolio=True).values_list("name", flat=True))
        self.assertEqual(marcados, {"IMPULSE Agency", "LUNOW"})
        self.assertFalse(PartnerGroup.objects.get(agency=self.ag, name="Não está em um grupo").outside_auto_portfolio)


class FichaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.admin = F.user(role="admin", ag=cls.ag, first_name="Mariana")
        cls.ana = F.user(role="gestora", ag=cls.ag, first_name="Ana")
        cls.bia = F.user(role="gestora", ag=cls.ag, first_name="Bia")
        cls.da_ana = F.creator(cls.ag, username="da.ana")
        cls.da_bia = F.creator(cls.ag, username="da.bia")
        assign_manager(cls.da_ana, cls.ana)
        assign_manager(cls.da_bia, cls.bia)
        AgencySettings.objects.filter(agency=cls.ag).update(default_manager=cls.ana)
        set_context()

    def tearDown(self):
        set_context()

    def _passar(self, c, para):
        return self.client.post(reverse("g_creator_action", args=[c.pk]), {"a": "assign", "manager": para.pk})

    def test_gestora_padrao_ve_o_botao_e_passa_o_criador(self):
        self.client.force_login(self.ana)
        self.assertContains(self.client.get(reverse("g_creator", args=[self.da_ana.pk])), "tira o criador da sua carteira")
        r = self._passar(self.da_ana, self.bia)
        self.assertRedirects(r, reverse("g_creators"), fetch_redirect_response=False)
        self.assertEqual(_gestora(self.da_ana), self.bia.pk)
        with system_context():
            self.assertEqual(PortfolioAssignment.objects.get(creator=self.da_ana, valid_to__isnull=True).assigned_by_id, self.ana.pk)
        self.assertEqual(self.client.get(reverse("g_creator", args=[self.da_ana.pk])).status_code, 404)  # deixou de ver

    def test_outra_gestora_nao_passa(self):
        self.client.force_login(self.bia)
        self.assertNotContains(self.client.get(reverse("g_creator", args=[self.da_bia.pk])), 'value="assign"')
        self.assertEqual(self._passar(self.da_bia, self.ana).status_code, 403)
        self.assertEqual(_gestora(self.da_bia), self.bia.pk)

    def test_gestora_padrao_nao_mexe_em_criador_de_outra_carteira(self):
        self.client.force_login(self.ana)
        self.assertIn(self._passar(self.da_bia, self.ana).status_code, (403, 404))
        self.assertEqual(_gestora(self.da_bia), self.bia.pk)

    def test_socias_continuam_passando(self):
        self.client.force_login(self.admin)
        self._passar(self.da_bia, self.ana)
        self.assertEqual(_gestora(self.da_bia), self.ana.pk)

    def test_historico_mostra_automatica(self):
        with system_context():
            c = F.creator(self.ag, username="novo.auto")
            c.partner_group = PartnerGroup.objects.get(agency=self.ag, name="Não está em um grupo")
            from core.access import auto_assign_new

            auto_assign_new(c)
        self.client.force_login(self.ana)
        self.assertContains(self.client.get(reverse("g_creator", args=[c.pk])), "automática (gestora padrão)")
