"""Fila de convites de agência (seção 4 da especificação dos leads, 16/12/2026; regras em crm/invites.py).

Porta da rotina (envio, leitura sem o código, avisado), tela Convites a enviar (só sócias), código registrado pela
recrutadora na tela do lead, convites enviados no Painel dos leads e o isolamento do código no banco. Só dados fictícios.
"""
import json

from django.db import transaction
from django.db.utils import DatabaseError
from django.test import Client, TestCase
from django.utils import timezone

from core.models import Membership
from core.rls import as_user, set_context, system_context
from crm.models import Lead, LeadEvent, LeadInvite
from data import port
from engage.models import Notification

from . import factories as F
from .test_leads import lead_json

URL = "/api/importacao/convites/"
AVISADO = "/api/importacao/convites/avisado/"


def convite(usuario="@teste_conv1", codigo="ABCDEF", **kw):
    return {"usuario": usuario, "codigo": codigo, "canal_origem": "julia", "recebido_em": timezone.localdate().isoformat(), **kw}


class ConvitesTests(TestCase):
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
        cls.chave = port.new_key(cls.ag, by=cls.admin)
        set_context()

    def setUp(self):
        self.api = Client(enforce_csrf_checks=True)

    def tearDown(self):
        set_context()

    def call(self, method, url, body=None, chave=None):
        extra = {} if chave is False else {"HTTP_AUTHORIZATION": f"Bearer {chave or self.chave}"}
        if method == "GET":
            r = self.api.get(url, **extra)
        else:
            r = self.api.post(url, json.dumps(body), content_type="application/json", **extra)
        return r.status_code, r.json()

    def send(self, *items):
        return self.call("POST", URL, {"convites": list(items)})

    def lead_post(self, *leads):
        return self.call("POST", "/api/importacao/leads/", {"leads": list(leads)})

    def invite(self, usuario="@teste_conv1"):
        with system_context():
            return LeadInvite.objects.get(username=usuario)

    def screen(self, user):
        c = Client()
        c.force_login(user)
        return c

    # ------------------------------------------------------------ porta da rotina
    def test_envio_entra_a_enviar_e_reenvio_nao_duplica_nem_muda_o_status(self):
        code, resp = self.send(convite(), convite("@Teste_Conv2", "XYZ123"))
        self.assertEqual((code, resp["ok"], set(resp["criados"])), (200, True, {"@teste_conv1", "@teste_conv2"}))
        self.assertEqual(self.invite().status, "a_enviar")
        code, resp = self.send(convite())  # o mesmo
        self.assertEqual(resp["mantidos"], [{"usuario": "@teste_conv1", "status": "a_enviar"}])
        code, resp = self.send(convite(codigo="NOVO99"))  # código novo ainda a enviar: troca o código
        self.assertEqual(resp["atualizados"], ["@teste_conv1"])
        self.assertEqual(self.invite().code, "NOVO99")
        with system_context():
            self.assertEqual(LeadInvite.objects.count(), 2)
        # erros não impedem os outros
        code, resp = self.send(convite("@ok_demo"), {"usuario": "", "codigo": "ABCDEF"}, convite("@curto_demo", "AB"))
        self.assertEqual((resp["criados"], len(resp["erros"])), (["@ok_demo"], 2))
        with system_context():  # a porta registra só as contagens (sem @ nem código)
            from core.models import AuditLog
            log = AuditLog.objects.filter(action="convites_da_rotina").latest("pk")
            self.assertNotIn("ABCDEF", json.dumps(log.detail))

    def test_sem_chave_ou_com_chave_errada_recusa(self):
        for metodo, url in (("POST", URL), ("GET", URL), ("POST", AVISADO)):
            for chave in (False, "hera_errada"):
                self.assertEqual(self.call(metodo, url, {"convites": [convite()], "usuarios": []}, chave=chave)[0], 401)
        with system_context():
            self.assertFalse(LeadInvite.objects.exists())

    def test_enviado_aparece_na_leitura_sem_o_codigo_e_some_depois_de_avisado(self):
        self.lead_post(lead_json("@teste_conv1"))
        self.send(convite())
        _, resp = self.call("GET", URL + "?status=enviado&avisado=false")
        self.assertEqual(resp["convites"], [])
        # a sócia marca enviado na tela
        tela = self.screen(self.admin)
        pagina = tela.get("/gestao/leads/convites/")
        for texto in ("ABCDEF", "@teste_conv1", "Regular", "3 anos", "Português", "Adrielly"):
            self.assertContains(pagina, texto)
        r = tela.post("/gestao/leads/convites/", {"convite": self.invite().pk, "status": "enviado"}, follow=True)
        self.assertContains(r, "@teste_conv1: Enviado.")
        inv = self.invite()
        self.assertEqual((inv.status, inv.marked_by_id), ("enviado", self.admin.pk))
        _, resp = self.call("GET", URL + "?status=enviado&avisado=false")
        self.assertEqual(resp["convites"], [{"usuario": "@teste_conv1", "status": "enviado",
                                             "enviado_em": timezone.localdate().isoformat(), "avisado": False}])
        self.assertNotIn("ABCDEF", json.dumps(resp))
        # a recrutadora do lead recebe aviso, e o histórico do lead registra
        with system_context():
            self.assertTrue(Notification.objects.filter(user=self.adri, kind="lead", title__contains="Convite enviado").exists())
            self.assertTrue(LeadEvent.objects.filter(lead__username="@teste_conv1", kind="convite", new="Enviado").exists())
        # a rotina avisou o criador
        code, resp = self.call("POST", AVISADO, {"usuarios": ["@teste_conv1", "@nao_existe"]})
        self.assertEqual((code, resp["avisados"], len(resp["erros"])), (200, ["@teste_conv1"], 1))
        self.assertEqual(self.call("GET", URL + "?status=enviado&avisado=false")[1]["convites"], [])
        self.assertEqual(len(self.call("GET", URL + "?avisado=true")[1]["convites"]), 1)
        # enviado não muda com reenvio de outro código
        self.assertEqual(self.send(convite(codigo="OUTRO1"))[1]["mantidos"], [{"usuario": "@teste_conv1", "status": "enviado"}])
        self.assertEqual(self.invite().code, "ABCDEF")
        # desfazer volta para a fila e zera o "avisado"
        tela.post("/gestao/leads/convites/", {"convite": inv.pk, "status": "a_enviar"})
        inv = self.invite()
        self.assertEqual((inv.status, inv.notified_at, inv.marked_by_id), ("a_enviar", None, None))

    def test_codigo_invalido_volta_para_a_fila_com_o_codigo_novo(self):
        self.send(convite())
        tela = self.screen(self.admin)
        tela.post("/gestao/leads/convites/", {"convite": self.invite().pk, "status": "codigo_invalido"})
        self.call("POST", AVISADO, {"usuarios": ["@teste_conv1"]})
        _, resp = self.call("GET", URL + "?status=codigo_invalido")
        self.assertEqual(resp["convites"][0]["avisado"], True)
        self.assertEqual(self.send(convite(codigo="NOVO77"))[1]["atualizados"], ["@teste_conv1"])
        inv = self.invite()
        self.assertEqual((inv.status, inv.code, inv.notified_at, inv.marked_at), ("a_enviar", "NOVO77", None, None))

    # ------------------------------------------------------------ telas
    def test_so_as_socias_abrem_convites_a_enviar(self):
        self.send(convite())
        for quem in (self.adri, self.gestora):
            tela = self.screen(quem)
            self.assertEqual(tela.get("/gestao/leads/convites/").status_code, 403)
            self.assertEqual(tela.post("/gestao/leads/convites/", {"convite": self.invite().pk, "status": "enviado"}).status_code, 403)
            self.assertNotContains(tela.get("/gestao/", follow=True), "Convites a enviar")
        self.assertEqual(self.invite().status, "a_enviar")
        menu = self.screen(self.admin).get("/gestao/leads/").content.decode("utf-8")
        self.assertIn("Convites a enviar", menu)
        self.assertIn('<span class="pill pink">1</span>', menu)

    def test_recrutadora_registra_o_codigo_do_lead_dela(self):
        self.lead_post(lead_json("@teste_conv1"))
        with system_context():
            pk = Lead.objects.get(username="@teste_conv1").pk
        url = f"/gestao/leads/{pk}/"
        # a outra recrutadora não registra nem vê
        fer = self.screen(self.fer)
        r = fer.post(url, {"a": "invite", "codigo": "FER123"}, follow=True)
        self.assertContains(r, "Só a recrutadora que atende registra o código")
        with system_context():
            self.assertFalse(LeadInvite.objects.exists())
        # a dona do lead registra; vira "a enviar" na fila das sócias
        adri = self.screen(self.adri)
        self.assertContains(adri.get(url), "Registrar código")
        r = adri.post(url, {"a": "invite", "codigo": "ADR 456"}, follow=True)
        self.assertContains(r, "Código registrado")
        self.assertContains(r, "ADR456")
        inv = self.invite()
        self.assertEqual((inv.status, inv.code, inv.created_by_id, inv.channel_code), ("a_enviar", "ADR456", self.adri.pk, "julia"))
        self.assertContains(self.screen(self.admin).get("/gestao/leads/convites/"), "ADR456")
        self.assertNotContains(fer.get(url), "ADR456")
        # depois de enviado, ela não troca mais o código
        self.screen(self.admin).post("/gestao/leads/convites/", {"convite": inv.pk, "status": "enviado"})
        self.assertNotContains(adri.get(url), "Trocar código")
        adri.post(url, {"a": "invite", "codigo": "TROCA1"})
        self.assertEqual(self.invite().code, "ADR456")
        # o código não vai para o registro de ações da gestão
        with system_context():
            from core.models import AuditLog
            self.assertFalse(any("ADR" in json.dumps(a.detail) for a in AuditLog.objects.filter(actor=self.adri)))

    def test_painel_conta_convites_enviados(self):
        self.lead_post(lead_json("@teste_conv1"), lead_json("@teste_conv2"))
        self.send(convite(), convite("@teste_conv2", "XYZ999"))
        self.screen(self.admin).post("/gestao/leads/convites/", {"convite": self.invite().pk, "status": "enviado"})
        painel = self.screen(self.admin).get("/gestao/leads/painel/").content.decode("utf-8")
        # Julia × Adrielly: 2 atendidos, 0 conversaram, 1 convite enviado
        self.assertRegex(painel, r'<td>Julia</td><td>Adrielly</td><td class="num">2</td><td class="num">0</td><td class="num">1</td>')

    # ------------------------------------------------------------ banco (só o RLS protege)
    def test_codigo_so_para_a_socia_e_a_recrutadora_do_lead(self):
        self.lead_post(lead_json("@teste_conv1"))
        self.send(convite(), convite("@sem_lead", "SEMLEAD1"))
        with as_user(self.admin):
            self.assertEqual(LeadInvite.objects.count(), 2)
        with as_user(self.adri):
            self.assertEqual(list(LeadInvite.objects.values_list("username", flat=True)), ["@teste_conv1"])
            # ela não marca enviado nem avisado por fora da tela
            for campos in ({"status": "enviado"}, {"notified_at": timezone.now()}, {"marked_by": self.adri}):
                with self.assertRaises(DatabaseError):
                    with transaction.atomic():
                        LeadInvite.objects.filter(username="@teste_conv1").update(**campos)
            self.assertEqual(LeadInvite.objects.filter(username="@teste_conv1").delete()[0], 0)
            with self.assertRaises(DatabaseError):  # nem cria convite de @ que não é dela
                with transaction.atomic():
                    LeadInvite.objects.create(agency=self.ag, username="@outro_demo", code="ABCDEF",
                                              received_on=timezone.localdate(), created_by=self.adri)
        for quem in (self.fer, self.gestora):
            with as_user(quem):
                self.assertEqual(LeadInvite.objects.count(), 0)
