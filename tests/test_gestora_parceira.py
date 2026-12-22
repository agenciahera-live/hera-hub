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
            # Campanha da Agência lida do Backstage (22/12/2026): também é interna da Hera
            agencia = Campaign.objects.create(agency=self.ag, name="Agencia Hera Demo", source="backstage", backstage_tab="agencia",
                                              featured=True, start=hoje, end=hoje + dt.timedelta(days=5), read_at=timezone.now())
        self.client.force_login(self.pl)
        r = self.client.get(reverse("g_campaigns"))
        self.assertContains(r, "Campanha TikTok Demo")
        self.assertNotContains(r, "Interna Hera Demo")
        self.assertNotContains(r, "Agencia Hera Demo")
        self.assertNotContains(r, "Campanhas da Agência")
        self.assertEqual(self.client.get(reverse("g_campaign", args=[interna.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("g_campaign", args=[agencia.pk])).status_code, 404)
        with system_context():
            outra = Campaign.objects.create(agency=self.ag, name="Outra Agencia Demo", source="backstage", backstage_tab="agencia",
                                            featured=True, start=hoje, end=hoje + dt.timedelta(days=5), read_at=timezone.now())
        # a sócia libera campanha por campanha, para o grupo (22/12/2026); a gestora da Hera não consegue liberar
        gh = F.user(role="gestora", ag=self.ag)
        self.client.force_login(gh)
        self.assertEqual(self.client.post(reverse("g_campaigns"), {"id": agencia.pk, "a": "partner", "group": self.lunow.pk}).status_code, 403)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("g_campaigns"))
        self.assertContains(r, "Liberar para Lunow Demo")
        self.assertNotContains(r, "Liberar para Impulse Demo")  # Impulse ainda sem gestora parceira
        self.client.post(reverse("g_campaigns"), {"id": outra.pk, "a": "partner", "group": self.impulse.pk})  # outro grupo: não vale
        self.client.post(reverse("g_campaigns"), {"id": agencia.pk, "a": "partner", "group": self.lunow.pk})
        self.assertContains(self.client.get(reverse("g_campaigns")), "✓ Lunow Demo vê · tirar")
        self.client.force_login(self.pl)
        r = self.client.get(reverse("g_campaigns"))
        self.assertContains(r, "Agencia Hera Demo")
        self.assertNotContains(r, "Outra Agencia Demo")  # só a liberada para o grupo dela
        self.assertContains(r, "Campanhas da Agência")
        self.assertNotContains(r, "Liberar para")
        self.assertNotContains(r, "Interna Hera Demo")  # a cadastrada à mão no app continua fora
        self.assertEqual(self.client.get(reverse("g_campaign", args=[agencia.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("g_campaign", args=[outra.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("g_campaigns"), {"id": agencia.pk, "a": "focus"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("g_campaigns"), {"id": agencia.pk, "a": "partner", "group": self.lunow.pk}).status_code, 403)
        # a sócia tira a liberação: some de novo
        self.client.force_login(self.admin)
        self.client.post(reverse("g_campaigns"), {"id": agencia.pk, "a": "partner", "group": self.lunow.pk})
        self.client.get(reverse("g_campaigns"))  # mostra o aviso da sócia
        self.client.force_login(self.pl)
        r = self.client.get(reverse("g_campaigns"))
        self.assertNotContains(r, "Agencia Hera Demo")
        self.assertNotContains(r, "Campanhas da Agência")
        self.assertEqual(self.client.get(reverse("g_campaign", args=[agencia.pk])).status_code, 404)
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


def _png(size=(800, 300), color=(30, 90, 160, 255)):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, "PNG")
    return SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")


class MarcaDoGrupoTests(TestCase):
    """Logo e cor do app para o grupo parceiro (pedido de 03/12/2026; core/branding.py e web/migrations/0026)."""

    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.lunow = PartnerGroup.objects.create(agency=cls.ag, name="Lunow Demo", streamer_access_enabled=True)
        cls.impulse = PartnerGroup.objects.create(agency=cls.ag, name="Impulse Demo", streamer_access_enabled=True)
        cls.pl = _parceira(cls.ag, cls.lunow, first_name="Lu")
        cls.gx = F.user(role="gestora", ag=cls.ag)
        cls.admin = F.user(role="admin", ag=cls.ag)
        cls.su = F.user()
        cls.l1 = F.creator(cls.ag, username="lunow.app.demo", partner_group=cls.lunow, streamer_user=cls.su)
        cls.hu = F.user()
        cls.hera = F.creator(cls.ag, username="hera.app.demo", streamer_user=cls.hu)
        set_context()

    def tearDown(self):
        set_context()

    def _brand(self, group):
        from core.models import PartnerBrand

        with system_context():
            return PartnerBrand.objects.filter(partner_group=group).first()

    def test_paleta_com_contraste_para_texto_branco(self):
        from core import branding as B

        for key, _, hexa in B.PALETTE:
            self.assertGreaterEqual(B.contrast_with_white(hexa), 4.5, key)
        self.assertEqual(B.color_vars(B.DEFAULT_COLOR), {})
        self.assertEqual(B.color_vars("qualquer"), {})
        self.assertEqual(B.color_vars("azul")["--purple"], "#1f5fa8")

    def test_logo_e_reduzido_e_arquivo_que_nao_e_imagem_e_recusado(self):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from core import branding as B

        png = B.process_logo(_png((1200, 400)))
        im = Image.open(io.BytesIO(png))
        self.assertEqual(im.format, "PNG")
        self.assertLessEqual(im.size[0], 600)
        self.assertLessEqual(im.size[1], 240)
        with self.assertRaises(B.BrandError):
            B.process_logo(SimpleUploadedFile("logo.png", b"<svg onload=alert(1)>", content_type="image/png"))
        grande = SimpleUploadedFile("logo.png", b"0" * (B.MAX_UPLOAD + 1), content_type="image/png")
        with self.assertRaises(B.BrandError):
            B.process_logo(grande)

    def test_quem_abre_a_tela(self):
        self.client.force_login(self.pl)
        r = self.client.get(reverse("g_partner_brand"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Lunow Demo")
        self.assertNotContains(r, "Impulse Demo")
        self.client.force_login(self.gx)
        self.assertEqual(self.client.get(reverse("g_partner_brand")).status_code, 403)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("g_partner_brand"))
        self.assertContains(r, "Lunow Demo")
        self.assertContains(r, "Impulse Demo")

    def test_parceira_salva_so_no_grupo_dela(self):
        self.client.force_login(self.pl)
        # tentar mandar o grupo de outra parceira cai no grupo dela
        self.client.post(reverse("g_partner_brand"), {"group": self.impulse.pk, "a": "save", "color": "azul", "logo": _png()})
        self.assertIsNone(self._brand(self.impulse))
        b = self._brand(self.lunow)
        self.assertEqual(b.color, "azul")
        self.assertTrue(b.has_logo)
        self.assertEqual(b.updated_by, self.pl)
        # cor fora da paleta é recusada
        self.client.post(reverse("g_partner_brand"), {"group": self.lunow.pk, "a": "save", "color": "#ff0000"})
        self.assertEqual(self._brand(self.lunow).color, "azul")

    def test_banco_barra_quem_nao_cuida_do_grupo(self):
        from core.models import PartnerBrand

        with as_user(self.pl):
            PartnerBrand.objects.create(agency=self.ag, partner_group=self.lunow, color="verde")
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    PartnerBrand.objects.create(agency=self.ag, partner_group=self.impulse, color="verde")
        with as_user(self.gx):
            self.assertEqual(PartnerBrand.objects.filter(partner_group=self.lunow).update(color="rosa"), 0)
        with as_user(self.admin):
            self.assertEqual(PartnerBrand.objects.filter(partner_group=self.lunow).update(color="rosa"), 1)

    def test_app_do_grupo_com_logo_e_cor_e_hera_igual(self):
        self.client.force_login(self.pl)
        self.client.post(reverse("g_partner_brand"), {"group": self.lunow.pk, "a": "save", "color": "azul", "logo": _png()})
        self.client.force_login(self.su)
        r = self.client.get(reverse("faq"))
        self.assertContains(r, reverse("partner_logo", args=[self.lunow.pk]))
        self.assertContains(r, "com <img")
        self.assertContains(r, "--purple:#1f5fa8")
        logo = self.client.get(reverse("partner_logo", args=[self.lunow.pk]))
        self.assertEqual((logo.status_code, logo["Content-Type"]), (200, "image/png"))
        # criador da Hera: tudo como sempre
        self.client.force_login(self.hu)
        r = self.client.get(reverse("faq"))
        self.assertNotContains(r, "partner-logo")
        self.assertNotContains(r, "--purple:")
        # quem não é da agência não vê o logo
        self.client.force_login(F.user())
        self.assertEqual(self.client.get(reverse("partner_logo", args=[self.lunow.pk])).status_code, 404)

    def test_voltar_ao_padrao_da_hera(self):
        self.client.force_login(self.pl)
        self.client.post(reverse("g_partner_brand"), {"group": self.lunow.pk, "a": "save", "color": "vinho", "logo": _png()})
        self.client.force_login(self.admin)
        self.client.post(reverse("g_partner_brand"), {"group": self.lunow.pk, "a": "reset"})
        b = self._brand(self.lunow)
        self.assertEqual((b.color, b.has_logo), ("", False))
        self.client.force_login(self.su)
        r = self.client.get(reverse("faq"))
        self.assertNotContains(r, "partner-logo")
        self.assertNotContains(r, "--purple:")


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
