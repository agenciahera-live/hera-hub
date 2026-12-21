"""Convites de agência (seção 4 da especificação dos leads, 16/12/2026; regras em crm/invites.py).

O app não guarda o código do criador (ele expira em 10 minutos). A recrutadora marca "Convite enviado" na ficha
do lead; a rotina pode avisar pedidos de convite; as sócias veem tudo na tela Convites; a rotina lê os enviados e
confirma que avisou o criador; o Painel dos leads conta os convites. Só dados fictícios.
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
TELA = "/gestao/leads/convites/"


def convite(usuario="@teste_conv1", **kw):
    return {"usuario": usuario, "canal_origem": "julia", "recebido_em": timezone.localdate().isoformat(), **kw}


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

    def lead_url(self, usuario="@teste_conv1"):
        with system_context():
            return f"/gestao/leads/{Lead.objects.get(username=usuario).pk}/"

    def invite(self, usuario="@teste_conv1"):
        with system_context():
            return LeadInvite.objects.filter(username=usuario).first()

    def screen(self, user):
        c = Client()
        c.force_login(user)
        return c

    # ------------------------------------------------------------ ficha do lead (recrutadora)
    def test_recrutadora_marca_enviado_sem_codigo_e_desfaz(self):
        self.lead_post(lead_json("@teste_conv1"))
        url = self.lead_url()
        adri = self.screen(self.adri)
        pagina = adri.get(url)
        for texto in ("Marcar convite enviado", "Regular", "3 anos", "Português"):
            self.assertContains(pagina, texto)
        self.assertNotContains(pagina, 'name="codigo"')
        r = adri.post(url, {"a": "invite"}, follow=True)
        self.assertContains(r, "Convite marcado como enviado")
        inv = self.invite()
        self.assertEqual((inv.status, inv.marked_by_id, inv.created_by_id, inv.channel_code), ("enviado", self.adri.pk, self.adri.pk, "julia"))
        with system_context():
            self.assertTrue(LeadEvent.objects.filter(lead__username="@teste_conv1", kind="convite", new="Enviado").exists())
            self.assertFalse(Notification.objects.filter(user=self.adri, title__contains="Convite").exists())  # não avisa ela mesma
        # a rotina lê e avisa o criador
        _, resp = self.call("GET", URL + "?status=enviado&avisado=false")
        self.assertEqual(resp["convites"], [{"usuario": "@teste_conv1", "status": "enviado",
                                             "enviado_em": timezone.localdate().isoformat(), "avisado": False}])
        # ela desfaz o que marcou errado: o registro some (nunca esteve na fila)
        self.assertContains(adri.get(url), "Desfazer")
        r = adri.post(url, {"a": "invite_undo"}, follow=True)
        self.assertContains(r, "Marcação do convite desfeita")
        self.assertIsNone(self.invite())

    def test_outra_recrutadora_nao_marca_nem_ve(self):
        self.lead_post(lead_json("@teste_conv1"))
        url = self.lead_url()
        fer = self.screen(self.fer)
        r = fer.post(url, {"a": "invite"}, follow=True)
        self.assertContains(r, "Só a recrutadora que atende marca o convite")
        self.assertIsNone(self.invite())
        self.screen(self.adri).post(url, {"a": "invite"})
        self.assertNotContains(fer.get(url), "Convite de agência")
        # e ela não desfaz o que a sócia marcou
        self.screen(self.admin).post(TELA, {"convite": self.invite().pk, "status": "recusado"})
        r = self.screen(self.adri).get(url)
        self.assertContains(r, "As sócias marcaram como recusado")
        self.assertNotContains(r, "Marcar convite enviado")
        self.screen(self.adri).post(url, {"a": "invite"})
        self.assertEqual(self.invite().status, "recusado")

    # ------------------------------------------------------------ porta da rotina
    def test_pedido_da_rotina_entra_sem_guardar_codigo_e_reenvio_nao_muda(self):
        code, resp = self.send(convite(codigo="ABCDEF"), convite("@Teste_Conv2"))
        self.assertEqual((code, resp["ok"], set(resp["criados"])), (200, True, {"@teste_conv1", "@teste_conv2"}))
        self.assertEqual(self.invite().status, "a_enviar")
        self.assertFalse(hasattr(self.invite(), "code"))
        self.assertEqual(self.send(convite())[1]["mantidos"], [{"usuario": "@teste_conv1", "status": "a_enviar"}])
        with system_context():
            self.assertEqual(LeadInvite.objects.count(), 2)
        code, resp = self.send(convite("@ok_demo"), {"usuario": ""}, convite("@data_demo", recebido_em="ontem"))
        self.assertEqual((resp["criados"], len(resp["erros"])), (["@ok_demo"], 2))

    def test_sem_chave_ou_com_chave_errada_recusa(self):
        for metodo, url in (("POST", URL), ("GET", URL), ("POST", AVISADO)):
            for chave in (False, "hera_errada"):
                self.assertEqual(self.call(metodo, url, {"convites": [convite()], "usuarios": []}, chave=chave)[0], 401)
        with system_context():
            self.assertFalse(LeadInvite.objects.exists())

    def test_socia_marca_pedido_da_rotina_avisado_e_desfazer(self):
        self.lead_post(lead_json("@teste_conv1"))
        self.send(convite())
        self.assertEqual(self.call("GET", URL + "?status=enviado&avisado=false")[1]["convites"], [])
        tela = self.screen(self.admin)
        pagina = tela.get(TELA)
        for texto in ("@teste_conv1", "Regular", "Adrielly", "Pediram convite"):
            self.assertContains(pagina, texto)
        r = tela.post(TELA, {"convite": self.invite().pk, "status": "enviado"}, follow=True)
        self.assertContains(r, "@teste_conv1: Enviado.")
        with system_context():  # a recrutadora do lead recebe aviso
            self.assertTrue(Notification.objects.filter(user=self.adri, kind="lead", title__contains="Convite enviado").exists())
        code, resp = self.call("POST", AVISADO, {"usuarios": ["@teste_conv1", "@nao_existe"]})
        self.assertEqual((code, resp["avisados"], len(resp["erros"])), (200, ["@teste_conv1"], 1))
        self.assertEqual(self.call("GET", URL + "?status=enviado&avisado=false")[1]["convites"], [])
        self.assertEqual(self.send(convite())[1]["mantidos"], [{"usuario": "@teste_conv1", "status": "enviado"}])
        # desfazer de um pedido da rotina volta para "a enviar" e zera o "avisado"
        tela.post(TELA, {"convite": self.invite().pk, "status": "a_enviar"})
        inv = self.invite()
        self.assertEqual((inv.status, inv.notified_at, inv.marked_by_id), ("a_enviar", None, None))
        # a recrutadora também pode marcar o pedido da rotina pela ficha
        self.screen(self.adri).post(self.lead_url(), {"a": "invite"})
        self.assertEqual((self.invite().status, self.invite().created_by_id), ("enviado", None))

    # ------------------------------------------------------------ telas
    def test_so_as_socias_abrem_a_tela_convites(self):
        self.send(convite())
        for quem in (self.adri, self.gestora):
            tela = self.screen(quem)
            self.assertEqual(tela.get(TELA).status_code, 403)
            self.assertEqual(tela.post(TELA, {"convite": self.invite().pk, "status": "enviado"}).status_code, 403)
            self.assertNotContains(tela.get("/gestao/", follow=True), TELA)
        self.assertEqual(self.invite().status, "a_enviar")
        menu = self.screen(self.admin).get("/gestao/leads/").content.decode("utf-8")
        self.assertIn(TELA, menu)
        self.assertIn('<span class="pill pink">1</span>', menu)

    def test_painel_conta_convites_enviados(self):
        self.lead_post(lead_json("@teste_conv1"), lead_json("@teste_conv2"))
        self.screen(self.adri).post(self.lead_url(), {"a": "invite"})
        painel = self.screen(self.admin).get("/gestao/leads/painel/").content.decode("utf-8")
        # Julia × Adrielly: 2 atendidos, 0 conversaram, 1 convite enviado
        self.assertRegex(painel, r'<td>Julia</td><td>Adrielly</td><td class="num">2</td><td class="num">0</td><td class="num">—</td><td class="num">0</td><td class="num">1</td>')

    # ------------------------------------------------------------ banco (só o RLS protege)
    def test_banco_so_deixa_a_socia_e_a_recrutadora_do_lead(self):
        self.lead_post(lead_json("@teste_conv1"))
        self.send(convite(), convite("@sem_lead"))
        with as_user(self.admin):
            self.assertEqual(LeadInvite.objects.count(), 2)
        with as_user(self.adri):
            self.assertEqual(list(LeadInvite.objects.values_list("username", flat=True)), ["@teste_conv1"])
            # ela não marca recusado, nem avisado, nem enviado em nome de outra pessoa
            for campos in ({"status": "recusado"}, {"notified_at": timezone.now()}, {"status": "enviado", "marked_by": self.admin}):
                with self.assertRaises(DatabaseError):
                    with transaction.atomic():
                        LeadInvite.objects.filter(username="@teste_conv1").update(**campos)
            # nem apaga o pedido que veio da rotina
            self.assertEqual(LeadInvite.objects.filter(username="@teste_conv1").delete()[0], 0)
            with self.assertRaises(DatabaseError):  # nem cria convite de @ que não é dela
                with transaction.atomic():
                    LeadInvite.objects.create(agency=self.ag, username="@outro_demo", status="enviado", marked_by=self.adri,
                                              marked_at=timezone.now(), received_on=timezone.localdate(), created_by=self.adri)
        for quem in (self.fer, self.gestora):
            with as_user(quem):
                self.assertEqual(LeadInvite.objects.count(), 0)
