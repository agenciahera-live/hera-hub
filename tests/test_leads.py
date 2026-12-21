"""Leads de recrutamento (16/12/2026; especificação "Leads de recrutamento no hera-hub", seções 1 a 3).

Um teste por critério de aceite da especificação (1 a 11), mais o isolamento no banco (RLS) do telefone e das
observações. Só dados fictícios.
"""
import datetime as dt
import json

from django.test import Client, TestCase
from django.utils import timezone

from core.models import AgencySettings, AuditLog, Membership
from core.rls import as_user, set_context, system_context
from crm import leads as L
from crm.models import Lead, LeadAttendance, LeadContact, LeadEvent, LeadNote
from data import importer, port
from engage.models import Notification

from . import factories as F
from .test_import import row, xlsx

URL = "/api/importacao/leads/"


def lead_json(usuario="@teste_lead1", **kw):
    d = {"usuario": usuario, "nome": "Lead fictício", "canal_origem": "julia", "origem_detalhe": "#teste",
         "whatsapp": "(61) 99999-0000", "recrutadora": "adrielly", "resumo_conversa": "[Julia] Fictício.",
         "qualificado": True, "qualificacao": "Fictício", "melhor_horario_contato": "depois das 19h",
         "perfil_potencial": "alto", "perfil_motivo": "Mostra o rosto, rotina de casa", "nicho": "rotina real",
         "seguidores": 3400, "ja_faz_live": True, "lead_em": timezone.localdate().isoformat(),
         "link": f"https://www.tiktok.com/{usuario}"}
    d.update(kw)
    return d


class LeadsBase(TestCase):
    """Agência, sócia, as duas recrutadoras e a chave da porta (usada também por tests/test_leads_primeiro_contato.py)."""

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
        cls.analista = F.user(role="analista", ag=cls.ag)
        cls.chave = port.new_key(cls.ag, by=cls.admin)
        set_context()

    def setUp(self):
        self.api = Client(enforce_csrf_checks=True)

    def tearDown(self):
        set_context()

    # ------------------------------------------------------------ ajudas
    def post(self, *leads, chave=None):
        extra = {} if chave is False else {"HTTP_AUTHORIZATION": f"Bearer {chave or self.chave}"}
        r = self.api.post(URL, json.dumps({"leads": list(leads)}), content_type="application/json", **extra)
        return r.status_code, r.json()

    def get(self, query="", chave=None):
        extra = {} if chave is False else {"HTTP_AUTHORIZATION": f"Bearer {chave or self.chave}"}
        r = self.api.get(URL + query, **extra)
        return r.status_code, r.json()

    def read(self, usuario):
        _, resp = self.get()
        return next((l for l in resp["leads"] if l["usuario"] == usuario), None)

    def lead(self, usuario):
        with system_context():
            return L.with_attendances(Lead.objects.filter(username=usuario)).get()

    def free_everything(self):
        """Prazos em 0 e os atendimentos abertos com um dia a mais: o lead parado fica livre (o dia em que um
        atendimento abre sempre protege, mesmo com prazo 0)."""
        um_dia = dt.timedelta(days=1)
        with system_context():
            AgencySettings.objects.filter(agency=self.ag).update(lead_new_days=0, lead_active_days=0, lead_no_interest_days=0)
            for a in LeadAttendance.objects.filter(ended_on__isnull=True):
                a.started_on -= um_dia
                a.status_since -= um_dia
                a.last_activity_at = a.last_activity_at - um_dia if a.last_activity_at else None
                a.save()


class LeadsTests(LeadsBase):
    # ------------------------------------------------------------ critério 1
    def test_1_envio_cria_os_dois_e_reenvio_atualiza_sem_duplicar(self):
        code, resp = self.post(lead_json("@Teste_Lead1"), lead_json("@teste_lead2", canal_origem="conta_oficial", whatsapp="119000000",
                                                                    qualificado=False))
        self.assertEqual(code, 200)
        self.assertTrue(resp["ok"])
        self.assertEqual(set(resp["criados"]), {"@teste_lead1", "@teste_lead2"})
        code, resp = self.post(lead_json("@teste_lead1", resumo_conversa="[Julia] Atualizado."))
        self.assertEqual(resp["atualizados"], ["@teste_lead1"])
        self.assertEqual(resp["criados"], [])
        with system_context():
            self.assertEqual(Lead.objects.count(), 2)
            self.assertEqual(LeadAttendance.objects.count(), 2)
            self.assertEqual(LeadAttendance.objects.get(lead__username="@teste_lead1").summary, "[Julia] Atualizado.")
            self.assertEqual(LeadContact.objects.get(lead__username="@teste_lead1").whatsapp, "61999990000")
            self.assertTrue(LeadContact.objects.get(lead__username="@teste_lead2").incomplete)  # menos de 10 dígitos
        # aviso de lead novo para a recrutadora
        with system_context():
            self.assertTrue(Notification.objects.filter(user=self.adri, kind="lead", title__startswith="2 leads novos").exists())

    def test_1b_um_lead_com_erro_nao_impede_os_outros(self):
        code, resp = self.post(lead_json("@teste_ok"), lead_json("@teste_ruim", recrutadora="quem_nao_existe"),
                               lead_json("@teste_canal", canal_origem="instagram"), {"nome": "sem usuario"})
        self.assertEqual(code, 200)
        self.assertEqual(resp["criados"], ["@teste_ok"])
        self.assertEqual({e["usuario"] for e in resp["erros"]}, {"@teste_ruim", "@teste_canal", ""})

    # ------------------------------------------------------------ critério 2
    def test_2_reenvio_mantem_o_que_a_recrutadora_escreveu(self):
        self.post(lead_json())
        lead = self.lead("@teste_lead1")
        proximo = timezone.localdate() + dt.timedelta(days=3)
        with as_user(self.adri):
            L.update_attendance(lead, self.adri, {"status": "em_conversa", "proximo_passo": "Mandar o vídeo",
                                                  "proximo_contato_em": proximo.isoformat(), "observacao": "Topou conversar."})
        self.post(lead_json(resumo_conversa="[Julia] Reenvio."))
        att = L.current(self.lead("@teste_lead1"))
        self.assertEqual((att.status, att.next_step, att.next_contact_on), ("em_conversa", "Mandar o vídeo", proximo))
        self.assertEqual(att.summary, "[Julia] Reenvio.")
        with system_context():
            self.assertEqual(LeadNote.objects.get().body, "Topou conversar.")

    # ------------------------------------------------------------ critério 3
    def test_3_em_atendimento_com_outra_origem_nao_muda_e_volta_em_origem_mantida(self):
        self.post(lead_json())
        _, resp = self.post(lead_json(canal_origem="conta_oficial", recrutadora="fernanda", perfil_potencial="baixo"))
        self.assertEqual(resp["origem_mantida"], [{"usuario": "@teste_lead1", "canal_origem": "julia", "recrutadora": "adrielly",
                                                   "situacao": "em_atendimento"}])
        lido = self.read("@teste_lead1")
        self.assertEqual((lido["canal_origem"], lido["recrutadora"], lido["atendimentos"]), ("julia", "adrielly", 1))
        self.assertEqual(lido["perfil_potencial"], "baixo")  # a análise do perfil a rotina pode atualizar sempre

    # ------------------------------------------------------------ critério 4
    def test_4_lead_livre_reenviado_abre_atendimento_novo(self):
        self.post(lead_json(canal_origem="conta_oficial"))
        self.free_everything()
        self.assertEqual(self.read("@teste_lead1")["situacao"], "livre")
        _, resp = self.post(lead_json(canal_origem="julia", recrutadora="fernanda"))
        self.assertEqual(resp["reabertos"], ["@teste_lead1"])
        lido = self.read("@teste_lead1")
        self.assertEqual((lido["canal_origem"], lido["recrutadora"], lido["originado_por"]), ("julia", "fernanda", "julia"))
        self.assertEqual(lido["origem_inicial"]["canal_origem"], "conta_oficial")
        self.assertEqual(lido["atendimentos"], 2)
        self.assertEqual(lido["situacao"], "em_atendimento")  # o atendimento novo protege, mesmo com prazo 0
        with system_context():
            antigo =LeadAttendance.objects.filter(lead__username="@teste_lead1").order_by("pk").first()
            self.assertEqual(antigo.end_reason, "liberado")
        with system_context():
            self.assertTrue(Notification.objects.filter(user=self.adri, kind="lead", title__contains="voltou pela rotina").exists())

    # ------------------------------------------------------------ critério 5
    def test_5_recrutadora_assume_lead_livre_de_outra(self):
        self.post(lead_json())
        lead = self.lead("@teste_lead1")
        with as_user(self.adri):
            L.update_attendance(lead, self.adri, {"observacao": "Observação da Adrielly."})
        tela = Client()
        tela.force_login(self.fer)
        # em atendimento: não pode ser assumido, e ela não vê telefone nem observações
        r = tela.get(f"/gestao/leads/{lead.pk}/")
        self.assertContains(r, "Em atendimento por Adrielly")
        self.assertNotContains(r, "61999990000")
        self.assertNotContains(r, "Observação da Adrielly")
        tela.post(f"/gestao/leads/{lead.pk}/assumir/", {"canal_origem": "instagram"})
        self.assertEqual(L.current(self.lead("@teste_lead1")).recruiter, self.adri)
        # livre: assume e passa a ver o telefone e as observações antigas
        self.free_everything()
        r = tela.post(f"/gestao/leads/{lead.pk}/assumir/", {"canal_origem": "instagram"}, follow=True)
        self.assertContains(r, "61999990000")
        self.assertContains(r, "https://wa.me/5561999990000")
        self.assertContains(r, "Observação da Adrielly.")
        att = L.current(self.lead("@teste_lead1"))
        self.assertEqual((att.recruiter, att.channel.code, att.origin, att.originated_by), (self.fer, "instagram", "recrutadora", self.fer))
        with system_context():
            self.assertTrue(Notification.objects.filter(user=self.adri, kind="lead", title__contains="assumido por Fernanda").exists())
        # a anterior deixa de ver o telefone
        tela.force_login(self.adri)
        self.assertNotContains(tela.get(f"/gestao/leads/{lead.pk}/"), "61999990000")

    # ------------------------------------------------------------ critério 6
    def test_6_cadastro_manual_do_instagram_e_canais_da_rotina_recusados(self):
        tela = Client()
        tela.force_login(self.adri)
        r = tela.post("/gestao/leads/novo/", {"usuario": "@teste_manual", "canal_origem": "instagram", "whatsapp": "61988887777",
                                              "perfil_potencial": "a_conferir", "observacao": "Achei no Instagram."})
        self.assertEqual(r.status_code, 302)
        lido = self.read("@teste_manual")
        self.assertEqual((lido["canal_origem"], lido["originado_por"], lido["recrutadora"]), ("instagram", "adrielly", "adrielly"))
        for canal in ("conta_oficial", "julia"):
            r = tela.post("/gestao/leads/novo/", {"usuario": f"@teste_{canal}", "canal_origem": canal})
            self.assertEqual(r.status_code, 400)
        self.assertNotContains(tela.get("/gestao/leads/novo/"), 'value="julia"')
        # o @ que já existe: não cria nada e mostra de quem é
        tela.force_login(self.fer)
        r = tela.post("/gestao/leads/novo/", {"usuario": "@TESTE_MANUAL", "canal_origem": "indicacao"})
        self.assertContains(r, "Em atendimento por Adrielly")
        with system_context():
            self.assertEqual(Lead.objects.count(), 1)
        # sem TikTok ainda: aceita o @ do Instagram
        r = tela.post("/gestao/leads/novo/", {"instagram": "@so_no_insta", "canal_origem": "instagram"})
        self.assertEqual(r.status_code, 302)
        # o telefone não vai para o registro de ações
        self.assertFalse(any("61988887777" in json.dumps(a.detail) for a in AuditLog.objects.all()))

    # ------------------------------------------------------------ critério 7
    def test_7_meus_leads_so_os_dela_livres_sem_telefone_e_sem_login_nada(self):
        self.post(lead_json("@teste_dela"), lead_json("@teste_outra", recrutadora="fernanda", whatsapp="11977776666"))
        tela = Client()
        tela.force_login(self.adri)
        r = tela.get("/gestao/leads/")
        self.assertContains(r, "@teste_dela")
        self.assertNotContains(r, "@teste_outra")
        self.free_everything()
        r = tela.get("/gestao/leads/livres/")
        self.assertContains(r, "@teste_outra")
        self.assertNotContains(r, "11977776666")
        self.assertContains(r, "Assumir lead")
        anon = Client()
        for url in ("/gestao/leads/", "/gestao/leads/livres/", "/gestao/leads/novo/"):
            self.assertEqual(anon.get(url).status_code, 302)
        for quem in (self.gestora, self.analista):
            anon.force_login(quem)
            self.assertEqual(anon.get("/gestao/leads/").status_code, 403)
            self.assertEqual(anon.get("/gestao/leads/livres/").status_code, 403)

    # ------------------------------------------------------------ critério 8
    def test_8_sem_chave_ou_com_chave_errada_recusa(self):
        self.assertIn(self.post(lead_json(), chave=False)[0], (401, 403))
        self.assertIn(self.get(chave="hera_errada")[0], (401, 403))
        with system_context():
            self.assertEqual(Lead.objects.count(), 0)

    # ------------------------------------------------------------ critério 9
    def test_9_leitura_devolve_potencial_e_nunca_telefone_nem_observacoes(self):
        self.post(lead_json())
        lead = self.lead("@teste_lead1")
        with as_user(self.adri):
            L.update_attendance(lead, self.adri, {"observacao": "Segredo da observação"})
        code, resp = self.get("?desde=" + timezone.localdate().isoformat())
        self.assertEqual(code, 200)
        texto = json.dumps(resp)
        self.assertNotIn("61999990000", texto)
        self.assertNotIn("Segredo", texto)
        lido = resp["leads"][0]
        self.assertNotIn("whatsapp", lido)
        self.assertNotIn("observacoes", lido)
        self.assertEqual(lido["perfil_potencial"], "alto")
        self.assertEqual(lido["situacao"], "em_atendimento")
        self.assertTrue(lido["atualizado_em"].endswith("-03:00"))
        # filtros
        self.assertEqual(self.get("?canal_origem=conta_oficial")[1]["leads"], [])
        self.assertEqual(self.get("?situacao=livre")[1]["leads"], [])
        self.assertEqual(self.get("?desde=2999-01-01")[1]["leads"], [])
        self.assertEqual(self.get("?situacao=qualquer")[0], 400)

    # ------------------------------------------------------------ critério 10
    def test_10_lead_que_entra_na_base_de_criadores_vira_agenciado_e_conta_no_painel(self):
        self.post(lead_json("@luna.demo"))
        with system_context():
            batch = importer.create_preview(self.ag, xlsx([row()]), "Dados do criador 2026_05_20 10_05 UTC+0.xlsx")
            importer.commit(batch)
        lead = self.lead("@luna.demo")
        att = L.current(lead)
        self.assertIsNotNone(lead.agenciado_on)
        self.assertIsNotNone(lead.creator_id)
        self.assertEqual((att.end_reason, att.status, att.agenciado_confirmed), ("agenciado", "agenciado", True))
        self.assertEqual(self.read("@luna.demo")["situacao"], "agenciado")
        hoje = timezone.localdate()
        with system_context():
            p = L.panel(self.ag, hoje - dt.timedelta(days=30), hoje)
        (canal, rec), r = p["rows"][0]
        self.assertEqual((canal, rec, r["atendidos"], r["agenciados"], r["confirmados"], r["taxa"]), ("Julia", "Adrielly", 1, 1, 1, 100))
        # agenciado nunca volta a ficar livre, nem com prazo zero
        self.free_everything()
        self.assertEqual(self.read("@luna.demo")["situacao"], "agenciado")
        # desfazer a importação devolve o lead a como estava
        with system_context():
            importer.revert(batch)
        lead = self.lead("@luna.demo")
        self.assertIsNone(lead.agenciado_on)
        self.assertEqual(L.current(lead).status, "novo")

    def test_10b_painel_so_para_socias(self):
        tela = Client()
        tela.force_login(self.adri)
        self.assertEqual(tela.get("/gestao/leads/painel/").status_code, 403)
        self.assertEqual(tela.get("/gestao/leads/exportar/").status_code, 403)
        tela.force_login(self.admin)
        self.assertEqual(tela.get("/gestao/leads/painel/").status_code, 200)
        self.post(lead_json())
        r = tela.get("/gestao/leads/exportar/")
        self.assertIn("61999990000", r.content.decode("utf-8"))  # a sócia exporta com o telefone

    def test_10c_recrutadora_so_ve_os_leads(self):
        """Decisão da Mariana em 16/12/2026: quem só é recrutadora vê apenas Meus leads, Leads livres e Adicionar lead."""
        tela = Client()
        tela.force_login(self.adri)
        r = tela.get("/gestao/", follow=True)
        self.assertEqual(r.redirect_chain[-1][0], "/gestao/leads/")
        menu = r.content.decode("utf-8")
        for texto in ("Meus leads", "Leads livres"):
            self.assertIn(texto, menu)
        for texto in ("Criadores", "Onboarding", "Graduação", "Campanhas", "Mensagens", "Batalhas", "Dúvidas", "Relatórios", "Premiações"):
            self.assertNotIn(f">{texto}<", menu)
        for url in ("/gestao/creators/", "/gestao/mensagens/", "/gestao/relatorios/", "/gestao/1a1/"):
            self.assertRedirects(tela.get(url), "/gestao/leads/", fetch_redirect_response=False)
        self.assertEqual(tela.post("/gestao/ausencia/", {"a": "start"}).status_code, 403)
        for url in ("/gestao/leads/", "/gestao/leads/livres/", "/gestao/leads/novo/"):
            self.assertEqual(tela.get(url).status_code, 200)
        # recrutadora que também é gestora continua com as telas da gestora
        with system_context():
            Membership.objects.create(user=self.fer, agency=self.ag, role="gestora")
        tela.force_login(self.fer)
        self.assertEqual(tela.get("/gestao/").status_code, 200)
        self.assertIn(">Criadores<", tela.get("/gestao/").content.decode("utf-8"))

    # ------------------------------------------------------------ critério 11
    def test_11_prazos_configuraveis_e_correcao_so_pela_socia_com_historico(self):
        self.post(lead_json())
        lead = self.lead("@teste_lead1")
        with system_context():
            st = AgencySettings.objects.get(agency=self.ag)
            self.assertEqual((st.lead_new_days, st.lead_active_days, st.lead_no_interest_days), (7, 15, 60))
            hoje = timezone.localdate()
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=7)), "em_atendimento")  # "há até 7 dias"
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=8)), "livre")
            st.lead_new_days = 10
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=8)), "em_atendimento")
            st.lead_new_days = 0  # o dia em que o atendimento abriu protege mesmo com prazo 0
            self.assertEqual(L.situation(lead, st, hoje), "em_atendimento")
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=1)), "livre")
        tela = Client()
        tela.force_login(self.adri)
        self.assertEqual(tela.post(f"/gestao/leads/{lead.pk}/", {"a": "correct", "canal_origem": "instagram"}).status_code, 404)
        self.assertEqual(L.current(self.lead("@teste_lead1")).channel.code, "julia")
        tela.force_login(self.admin)
        tela.post(f"/gestao/leads/{lead.pk}/", {"a": "correct", "canal_origem": "instagram", "recrutadora": self.fer.pk})
        att = L.current(self.lead("@teste_lead1"))
        self.assertEqual((att.channel.code, att.recruiter), ("instagram", self.fer))
        with system_context():
            ev = {e.kind: (e.old, e.new, e.author) for e in LeadEvent.objects.filter(lead=lead)}
        self.assertEqual(ev["correcao_canal"], ("julia", "instagram", self.admin))
        self.assertEqual(ev["correcao_recrutadora"], ("Adrielly", "Fernanda", self.admin))

    # ------------------------------------------------------------ regras da situação
    def test_proximo_contato_protege_e_sem_interesse_espera_60_dias(self):
        self.post(lead_json())
        lead = self.lead("@teste_lead1")
        hoje = timezone.localdate()
        with as_user(self.adri):
            L.update_attendance(lead, self.adri, {"proximo_contato_em": (hoje + dt.timedelta(days=25)).isoformat()})
            with self.assertRaises(L.LeadError):  # no máximo 30 dias à frente
                L.update_attendance(lead, self.adri, {"proximo_contato_em": (hoje + dt.timedelta(days=31)).isoformat()})
        with system_context():
            st = AgencySettings.objects.get(agency=self.ag)
            lead = self.lead("@teste_lead1")
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=25)), "em_atendimento")
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=26)), "livre")
        with as_user(self.adri):
            L.update_attendance(lead, self.adri, {"status": "sem_interesse", "proximo_contato_em": ""})
        with system_context():
            lead = self.lead("@teste_lead1")
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=60)), "em_atendimento")
            self.assertEqual(L.situation(lead, st, hoje + dt.timedelta(days=61)), "livre")  # "há mais de 60 dias"
        with as_user(self.adri):
            L.update_attendance(lead, self.adri, {"status": "nao_elegivel"})
        self.free_everything()
        self.assertEqual(self.read("@teste_lead1")["situacao"], "bloqueado")
        tela = Client()
        tela.force_login(self.admin)
        tela.post(f"/gestao/leads/{lead.pk}/", {"a": "reopen"})
        self.assertEqual(self.read("@teste_lead1")["situacao"], "livre")

    def test_criador_da_hera_nao_vira_lead(self):
        F.creator(self.ag, username="ja.criador")
        _, resp = self.post(lead_json("@ja.criador"))
        self.assertEqual(resp["criados"], [])
        self.assertIn("já é criador da Hera", resp["erros"][0]["mensagem"])


class LeadsIsolationTests(TestCase):
    """RLS: o telefone e as observações só para a recrutadora que atende e as sócias; outros papéis não leem leads."""

    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.admin = F.user(role="admin", ag=cls.ag)
        cls.a, cls.b = F.user(ag=cls.ag), F.user(ag=cls.ag)
        Membership.objects.create(user=cls.a, agency=cls.ag, role="recrutadora", lead_code="ra")
        Membership.objects.create(user=cls.b, agency=cls.ag, role="recrutadora", lead_code="rb")
        cls.gestora = F.user(role="gestora", ag=cls.ag)
        cls.analista = F.user(role="analista", ag=cls.ag)
        cls.su = F.user()
        F.creator(cls.ag, username="streamer.x", streamer_user=cls.su)
        L.receive_from_routine(cls.ag, {"leads": [lead_json("@iso_a", recrutadora="ra", whatsapp="61911112222")]})
        lead = Lead.objects.get()
        LeadNote.objects.create(agency=cls.ag, lead=lead, author=cls.a, body="nota")
        set_context()

    def tearDown(self):
        set_context()

    def test_telefone_e_observacoes_so_de_quem_atende_e_da_socia(self):
        for u, sees in ((self.a, True), (self.admin, True), (self.b, False)):
            with as_user(u):
                self.assertEqual(Lead.objects.count(), 1)  # o lead (sem telefone) as recrutadoras veem
                self.assertEqual(LeadContact.objects.exists(), sees)
                self.assertEqual(LeadNote.objects.exists(), sees)

    def test_outros_papeis_e_criador_nao_leem_leads(self):
        for u in (self.gestora, self.analista, self.su, None):
            with as_user(u):
                self.assertFalse(Lead.objects.exists())
                self.assertFalse(LeadAttendance.objects.exists())
                self.assertFalse(LeadContact.objects.exists())

    def test_recrutadora_nao_grava_no_lead_da_outra(self):
        from django.db import DatabaseError, transaction

        with as_user(self.b):
            lead = Lead.objects.get()
            att = LeadAttendance.objects.get()
            self.assertEqual(LeadAttendance.objects.filter(pk=att.pk).update(status="sem_interesse"), 0)
            self.assertEqual(Lead.objects.filter(pk=lead.pk).update(name="trocado"), 0)
            with self.assertRaises(DatabaseError), transaction.atomic():
                LeadNote.objects.create(agency=self.ag, lead=lead, author=self.b, body="intrusa")
