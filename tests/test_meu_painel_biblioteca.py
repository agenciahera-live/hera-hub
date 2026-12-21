"""Etapa 5 (21/12/2026): Meu painel da recrutadora e a biblioteca de materiais. Só dados inventados (.demo)."""
import datetime as dt
from decimal import Decimal

from django.db import DatabaseError, transaction
from django.test import Client, TestCase
from django.utils import timezone

from core.models import Membership
from core.rls import as_user, set_context, system_context
from crm import closing as CL
from crm import library as LB
from crm import recruitment as R
from crm.models import CommissionRule, LibraryMaterial, RecruiterAgent, RecruiterContract

from . import factories as F

ADRI, FER = "adri@painel.demo", "fer@painel.demo"
SCRIPT = """# Script de teste

## Mensagem 1

> Oi, [nome]! Aqui é do time da Hera.

| Situação | Status |
| --- | --- |
| Conversa | **em_conversa** |

<script>alert(1)</script>
"""


class MeuPainelBibliotecaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.admin = F.user(role="admin", ag=cls.ag, first_name="Mariana")
        cls.adri = F.user(ag=cls.ag, first_name="Adrielly")
        cls.fer = F.user(ag=cls.ag, first_name="Fernanda")
        Membership.objects.create(user=cls.adri, agency=cls.ag, role="recrutadora", lead_code="adrielly")
        Membership.objects.create(user=cls.fer, agency=cls.ag, role="recrutadora", lead_code="fernanda")
        cls.gestora = F.user(role="gestora", ag=cls.ag)
        RecruiterAgent.objects.create(agency=cls.ag, kind="recrutadora", email=ADRI, manager_name="Adri Demo", recruiter=cls.adri)
        RecruiterAgent.objects.create(agency=cls.ag, kind="recrutadora", email=FER, manager_name="Fer Demo", recruiter=cls.fer)
        for u, kind in ((cls.adri, "rpa"), (cls.fer, "mei")):
            RecruiterContract.objects.create(agency=cls.ag, recruiter=u, kind=kind, statement_name=f"{u.first_name} Demo",
                                             start_on=dt.date(2026, 8, 1), fixed=Decimal("500"))
        CommissionRule.objects.create(agency=cls.ag, valid_from=dt.date(2026, 8, 1), aditivo_signed=True)
        today = timezone.localdate()
        cls.month = today.replace(day=1)
        joined = f"{cls.month:%Y-%m}-02T12:00:00Z"
        R.receive_recruits(cls.ag, {"mes": f"{cls.month:%Y-%m}", "criadores": [
            {"creator_id": "7400000000000000001", "usuario": "@da.adri.demo", "convidado_por": ADRI, "entrou_em": joined, "lives_no_mes": 3},
            {"creator_id": "7400000000000000002", "usuario": "@da.fer.demo", "convidado_por": FER, "entrou_em": joined, "lives_no_mes": 4}]})
        R.receive_recruits(cls.ag, {"mes": "2026-10", "criadores": [
            {"creator_id": "7400000000000000003", "usuario": "@outubro.demo", "convidado_por": ADRI,
             "entrou_em": "2026-10-05T12:00:00Z", "lives_no_mes": 2}]})
        R.receive_evaluations(cls.ag, {"mes": "2026-10", "avaliados": [
            {"creator_id": "7400000000000000003", "gerente": "Adri Demo", "qualificado": True}]})
        set_context()

    def tearDown(self):
        set_context()

    # ------------------------------------------------------------ Meu painel
    def test_painel_mostra_so_os_numeros_dela(self):
        tela = Client()
        tela.force_login(self.adri)
        r = tela.get("/gestao/meu-painel/")
        self.assertContains(r, "@da.adri.demo")
        self.assertNotContains(r, "@da.fer.demo")
        self.assertNotContains(r, "Fernanda")
        self.assertContains(r, "Prévia")  # mês aberto
        self.assertNotContains(r, "Diamantes")
        self.assertContains(r, "Materiais")  # menu dela
        # a tela antiga de demonstrativos leva ao painel
        self.assertRedirects(tela.get("/gestao/meus-demonstrativos/"), "/gestao/meu-painel/")

    def test_mes_passado_so_mostra_valores_depois_do_ok(self):
        tela = Client()
        tela.force_login(self.adri)
        r = tela.get("/gestao/meu-painel/?mes=2026-10")
        self.assertContains(r, "Em conferência pela Hera")
        self.assertNotContains(r, "Baixar PDF")
        with as_user(self.admin):
            CL.approve(self.ag, self.adri, dt.date(2026, 10, 1), self.admin)
        r = tela.get("/gestao/meu-painel/?mes=2026-10")
        self.assertContains(r, "Conferido pela Hera")
        self.assertContains(r, "Baixar PDF")
        tela.force_login(self.fer)
        self.assertNotContains(tela.get("/gestao/meu-painel/?mes=2026-10"), "Baixar PDF")  # o da Adrielly não aparece para ela

    def test_painel_so_para_recrutadora(self):
        tela = Client()
        for quem in (self.gestora, self.admin):
            tela.force_login(quem)
            self.assertNotEqual(tela.get("/gestao/meu-painel/").status_code, 200)

    # ------------------------------------------------------------ biblioteca
    def material(self, **kw):
        with as_user(self.admin):
            return LibraryMaterial.objects.create(agency=self.ag, title="Script de teste", body=SCRIPT, created_by=self.admin, **kw)

    def test_material_formatado_aviso_de_versao_nova_e_arquivo(self):
        m = self.material()
        tela = Client()
        tela.force_login(self.adri)
        r = tela.get("/gestao/materiais/")
        self.assertContains(r, "versão nova")
        self.assertContains(tela.get("/gestao/leads/"), '<span class="pill pink">1</span>', html=False)  # contador no menu
        r = tela.get(f"/gestao/materiais/{m.pk}/")
        html = r.content.decode("utf-8")
        self.assertIn("<blockquote>", html)
        self.assertIn("<table>", html)
        self.assertNotIn("<script>alert(1)</script>", html)  # HTML escrito à mão não vale
        self.assertEqual(r["X-Robots-Tag"], "noindex, nofollow")
        self.assertNotContains(tela.get("/gestao/materiais/"), "versão nova")  # abriu a versão atual
        with as_user(self.admin):
            LibraryMaterial.objects.filter(pk=m.pk).update(version=2)
        self.assertContains(tela.get("/gestao/materiais/"), "versão nova")
        with as_user(self.admin):
            LibraryMaterial.objects.filter(pk=m.pk).update(archived=True)
        self.assertNotContains(tela.get("/gestao/materiais/"), "Script de teste")
        self.assertEqual(tela.get(f"/gestao/materiais/{m.pk}/").status_code, 404)

    def test_versao_nova_pela_tela_de_configuracoes(self):
        from web.admin import LibraryMaterialAdmin, LibraryMaterialForm

        m = self.material()
        form = LibraryMaterialForm(data={"title": m.title, "description": "", "body": m.body + "\nMais uma linha.",
                                         "order": 0, "new_version": "on"}, instance=m)
        self.assertTrue(form.is_valid(), form.errors)
        obj = form.save(commit=False)

        class Req:
            user = self.admin

        with as_user(self.admin):
            LibraryMaterialAdmin(LibraryMaterial, None).save_model(Req, obj, form, change=True)
            self.assertEqual(LibraryMaterial.objects.get(pk=m.pk).version, 2)

    def test_quem_le_e_quem_grava(self):
        m = self.material()
        with as_user(self.gestora):
            self.assertEqual(LibraryMaterial.objects.count(), 0)
        with as_user(self.adri):
            self.assertEqual(LibraryMaterial.objects.count(), 1)
            LB.mark_read(self.adri, m)
            with self.assertRaises(DatabaseError), transaction.atomic():
                LibraryMaterial.objects.create(agency=self.ag, title="De fora", body="x")
        with as_user(self.fer):
            self.assertEqual(LB.unread_count(self.fer, self.ag), 1)  # o "já li" é de cada uma
        tela = Client()
        tela.force_login(self.gestora)
        self.assertNotEqual(tela.get("/gestao/materiais/").status_code, 200)
        tela.force_login(self.admin)
        self.assertContains(tela.get("/gestao/materiais/"), "Cadastrar e editar")
