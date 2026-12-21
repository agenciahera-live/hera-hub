"""Recrutamento, etapa 2 (21/12/2026): tabela de agentes, de quem é cada recruta e as 5 portas da rotina
(recrutas_mes, atividade_criador, convites_backstage, funil_julia e fechamentos_historicos).

Só dados inventados (.demo): os @ e e-mails reais do arquivo de regras não entram aqui.
"""
import json

from django.test import Client, TestCase

from core.models import AuditLog, Membership
from core.rls import as_user, set_context, system_context
from crm import recruitment as R
from crm.models import (BackstageInvite, Creator, CreatorEvaluation, JuliaFunnelDay, Lead, LeadAttendance,
                        RecruitAttribution, RecruiterAgent, RecruiterClosing, RecruiterClosingLine, RecruitMonth)
from data import port

from . import factories as F

ADRI_EMAIL, FER_EMAIL, HERA_EMAIL, PARCEIRA_EMAIL = ("adri@recruta.demo", "fer@recruta.demo", "principal@hera.demo",
                                                     "parceira@outra.demo")


def recruta(cid, usuario, email=ADRI_EMAIL, **kw):
    d = {"creator_id": cid, "usuario": usuario, "convidado_por": email, "entrou_em": "2026-12-04T15:00:00Z",
         "grupo": "Hera", "saiu": False, "lives_no_mes": 10, "dias_validos_no_mes": 5, "diamantes_no_mes": 1200,
         "fonte_diamantes": "incentivos"}
    d.update(kw)
    return d


class RecrutamentoBackstageTests(TestCase):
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
        cls.financeiro = F.user(role="financeiro", ag=cls.ag)
        cls.chave = port.new_key(cls.ag, by=cls.admin)
        RecruiterAgent.objects.create(agency=cls.ag, kind="recrutadora", email=ADRI_EMAIL, manager_name="Adri Demo", recruiter=cls.adri)
        RecruiterAgent.objects.create(agency=cls.ag, kind="recrutadora", email=FER_EMAIL, manager_name="Fer Demo", recruiter=cls.fer)
        RecruiterAgent.objects.create(agency=cls.ag, kind="conta_principal", email=HERA_EMAIL, manager_name="Agência Demo")
        RecruiterAgent.objects.create(agency=cls.ag, kind="outra_origem", email=PARCEIRA_EMAIL, label="Parceira demo")
        set_context()

    def setUp(self):
        self.api = Client(enforce_csrf_checks=True)

    def tearDown(self):
        set_context()

    def post(self, path, body, chave=None):
        extra = {} if chave is False else {"HTTP_AUTHORIZATION": f"Bearer {chave or self.chave}"}
        r = self.api.post(f"/api/importacao/{path}/", json.dumps(body), content_type="application/json", **extra)
        return r.status_code, r.json()

    def att(self, cid):
        with system_context():
            return RecruitAttribution.objects.select_related("recruiter").get(tiktok_id=cid)

    # ------------------------------------------------------------ chave
    def test_todas_as_portas_recusam_sem_chave_ou_com_chave_errada(self):
        for path in ("recrutas_mes", "atividade_criador", "convites_backstage", "funil_julia", "fechamentos_historicos"):
            self.assertEqual(self.post(path, {}, chave=False)[0], 401, path)
            self.assertEqual(self.post(path, {}, chave="errada")[0], 401, path)
            self.assertEqual(self.api.get(f"/api/importacao/{path}/", HTTP_AUTHORIZATION=f"Bearer {self.chave}").status_code, 405)

    # ------------------------------------------------------------ recrutas_mes
    def test_recrutas_do_mes_pelo_email_de_quem_convidou_e_reenvio_sem_duplicar(self):
        code, resp = self.post("recrutas_mes", {"mes": "2026-12", "criadores": [
            recruta("7100000000000000001", "@luna.demo"),
            recruta("7100000000000000002", "@sol.demo", email=FER_EMAIL),
            recruta("7100000000000000003", "@mar.demo", email=HERA_EMAIL),
            recruta("7100000000000000004", "@rio.demo", email=PARCEIRA_EMAIL),
            recruta("7100000000000000005", "@ceu.demo", email="ninguem@nada.demo"),
            {"usuario": "@sem.id.demo"}]})
        self.assertEqual(code, 200)
        self.assertEqual(len(resp["criados"]), 5)
        self.assertEqual(resp["a_confirmar"], ["@mar.demo"])
        self.assertEqual(resp["agentes_nao_mapeados"], ["ninguem@nada.demo"])
        self.assertEqual([e["usuario"] for e in resp["erros"]], ["@sem.id.demo"])
        self.assertEqual((self.att("7100000000000000001").status, self.att("7100000000000000001").recruiter), ("recrutadora", self.adri))
        self.assertEqual(self.att("7100000000000000002").recruiter, self.fer)
        self.assertEqual(self.att("7100000000000000003").status, "pendente")  # conta principal: as sócias confirmam
        self.assertEqual(self.att("7100000000000000004").status, "fora")  # parceira: não conta para recrutadora
        self.assertEqual(self.att("7100000000000000005").status, "nao_mapeado")
        # reenvio: atualiza sem duplicar
        _, resp = self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000001", "@luna.demo", lives_no_mes=12)]})
        self.assertEqual(resp["atualizados"], ["@luna.demo"])
        with system_context():
            self.assertEqual(RecruitMonth.objects.count(), 5)
            self.assertEqual(RecruitMonth.objects.get(tiktok_id="7100000000000000001").lives, 12)
            self.assertTrue(AuditLog.objects.filter(action="recrutas_mes", detail__criados=5).exists())  # só contagens

    def test_criador_que_troca_de_arroba_continua_o_mesmo(self):
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000001", "@antigo.demo")]})
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000001", "@novo.demo")]})
        with system_context():
            self.assertEqual(RecruitMonth.objects.count(), 1)
            self.assertEqual(RecruitAttribution.objects.count(), 1)
        self.assertEqual(self.att("7100000000000000001").username, "@novo.demo")

    def test_entrada_em_utc_e_campos_invalidos(self):
        _, resp = self.post("recrutas_mes", {"mes": "2026-10", "criadores": [
            recruta("7100000000000000001", "@utc.demo", entrou_em="2026-09-30T21:16:00-03:00"),
            recruta("7100000000000000002", "@ruim.demo", lives_no_mes=-1),
            recruta("7100000000000000003", "@ruim2.demo", fonte_diamantes="outra")]})
        self.assertEqual(resp["criados"], ["@utc.demo"])
        self.assertEqual(len(resp["erros"]), 2)
        joined = self.att("7100000000000000001").joined_at
        self.assertEqual((joined.year, joined.month, joined.day, joined.hour), (2026, 10, 1, 0))  # 30/09 21:16 BRT = 01/10 UTC
        self.assertEqual(self.post("recrutas_mes", {"mes": "12/2026", "criadores": []})[0], 422)

    def test_socias_confirmam_a_conta_principal_e_a_importacao_nao_muda(self):
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000003", "@mar.demo", email=HERA_EMAIL)]})
        tela = Client()
        tela.force_login(self.admin)
        att = self.att("7100000000000000003")
        r = tela.get("/gestao/recrutas/?mes=2026-12")
        self.assertContains(r, "@mar.demo")
        self.assertContains(r, "É da Fernanda")
        r = tela.post("/gestao/recrutas/", {"a": "confirm", "recruta": att.pk, "quem": self.fer.pk, "mes": "2026-12"})
        self.assertEqual(r.status_code, 302)
        att = self.att("7100000000000000003")
        self.assertEqual((att.status, att.recruiter, att.by_partners, att.confirmed_by_id), ("recrutadora", self.fer, True, self.admin.pk))
        # reenvio da rotina não desfaz a confirmação
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000003", "@mar.demo", email=HERA_EMAIL)]})
        self.assertEqual(self.att("7100000000000000003").recruiter, self.fer)
        # "Não é de recrutadora" e "Desfazer"
        tela.post("/gestao/recrutas/", {"a": "confirm", "recruta": att.pk, "quem": "fora", "mes": "2026-12"})
        self.assertEqual(self.att("7100000000000000003").status, "fora")
        tela.post("/gestao/recrutas/", {"a": "undo", "recruta": att.pk, "mes": "2026-12"})
        self.assertEqual((self.att("7100000000000000003").status, self.att("7100000000000000003").by_partners), ("pendente", False))

    def test_mudar_a_tabela_de_agentes_recalcula_os_nao_confirmados(self):
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000005", "@ceu.demo", email="nova@recruta.demo")]})
        self.assertEqual(self.att("7100000000000000005").status, "nao_mapeado")
        with as_user(self.admin):
            RecruiterAgent.objects.create(agency=self.ag, kind="recrutadora", email="nova@recruta.demo", recruiter=self.adri)
            R.reapply_agents(self.ag)
        self.assertEqual(self.att("7100000000000000005").recruiter, self.adri)

    def test_ficha_do_criador_ganha_a_recrutadora_so_quando_esta_vazia_e_a_tela_mostra_conferir(self):
        vazio = F.creator(self.ag, username="vazio.demo")
        outra = F.creator(self.ag, username="outra.demo", recruited_by=self.fer)
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta(vazio.tiktok_id, "@vazio.demo"),
                                                                    recruta(outra.tiktok_id, "@outra.demo")]})
        with system_context():
            self.assertEqual(Creator.objects.get(pk=vazio.pk).recruited_by, self.adri)
            self.assertEqual(Creator.objects.get(pk=outra.pk).recruited_by, self.fer)  # o que estava escrito fica
        tela = Client()
        tela.force_login(self.admin)
        self.assertContains(tela.get("/gestao/recrutas/?mes=2026-12"), "na ficha do criador está Fernanda")

    def test_lead_atendido_por_outra_no_app_aparece_para_conferir(self):
        with system_context():
            from crm import leads as L

            L.ensure_channels(self.ag)
            lead = Lead.objects.create(agency=self.ag, username="@luna.demo", current_recruiter=self.fer)
            LeadAttendance.objects.create(agency=self.ag, lead=lead, channel=L.LeadChannel.objects.get(agency=self.ag, code="conta_oficial"),
                                          origin="rotina", recruiter=self.fer, started_on="2026-12-01", status_since="2026-12-01")
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000001", "@luna.demo")]})
        tela = Client()
        tela.force_login(self.admin)
        r = tela.get("/gestao/recrutas/?mes=2026-12")
        self.assertContains(r, "no app, o lead é de Fernanda")
        self.assertEqual(self.att("7100000000000000001").recruiter, self.adri)  # o fechamento segue o Backstage

    # ------------------------------------------------------------ atividade_criador
    def test_avaliados_do_mes_com_o_selo_do_backstage(self):
        av = {"creator_id": "7100000000000000001", "usuario": "@luna.demo", "gerente": "Adri Demo", "entrou_em": "2026-11-20",
              "dias_validos_14d": 5, "qualificado": True, "saiu_em": None}
        _, resp = self.post("atividade_criador", {"mes": "2026-12", "avaliados": [
            av, {**av, "creator_id": "7100000000000000002", "usuario": "@x.demo", "gerente": "Desconhecida", "qualificado": False},
            {**av, "creator_id": "7100000000000000003", "qualificado": "sim"}]})
        self.assertEqual(len(resp["criados"]), 2)
        self.assertEqual(resp["gerentes_nao_mapeados"], ["Desconhecida"])
        self.assertEqual(len(resp["erros"]), 1)  # "qualificado" precisa ser true ou false
        _, resp = self.post("atividade_criador", {"mes": "2026-12", "avaliados": [{**av, "dias_validos_14d": 6}]})
        self.assertEqual(resp["atualizados"], ["@luna.demo"])
        with system_context():
            self.assertEqual(CreatorEvaluation.objects.count(), 2)
            self.assertEqual(CreatorEvaluation.objects.get(tiktok_id="7100000000000000001").valid_days_14d, 6)

    # ------------------------------------------------------------ convites_backstage e funil_julia
    def test_convites_do_backstage_e_funil_da_julia_sem_duplicar(self):
        conv = {"usuario": "@luna.demo", "nome": "Luna", "convidado_por": ADRI_EMAIL, "status_convite": "convidado",
                "convidado_em": "2026-12-03"}
        _, resp = self.post("convites_backstage", {"convites": [conv, {**conv, "usuario": "@x.demo", "status_convite": "talvez"}]})
        self.assertEqual((resp["criados"], len(resp["erros"])), (["@luna.demo"], 1))
        _, resp = self.post("convites_backstage", {"convites": [{**conv, "status_convite": "entrou", "entrou_em": "2026-12-04",
                                                                 "creator_id": "7100000000000000001"}]})
        self.assertEqual(resp["atualizados"], ["@luna.demo"])
        with system_context():
            inv = BackstageInvite.objects.get()
            self.assertEqual((inv.status, inv.tiktok_id), ("entrou", "7100000000000000001"))
        dia = {"data": "2026-12-20", "disparos": 50, "responderam": 4, "qualificados": 1, "codigos": 1, "live_teste": 1, "agenciados": 0}
        self.assertEqual(self.post("funil_julia", {"dias": [dia]})[1]["criados"], ["2026-12-20"])
        self.assertEqual(self.post("funil_julia", {"dias": [{**dia, "agenciados": 1}]})[1]["atualizados"], ["2026-12-20"])
        with system_context():
            self.assertEqual(JuliaFunnelDay.objects.get().signed, 1)

    # ------------------------------------------------------------ fechamentos_historicos
    def historico(self, **kw):
        f = {"recrutadora": "fernanda", "mes": "2026-11", "estado": "pago", "regra": "Regra antiga (faixa cheia)", "fixo": 500.00,
             "linhas": [{"creator_id": "7100000000000000001", "usuario": "@luna.demo", "tipo": "ativo", "valor": 10.00},
                        {"usuario": "@sem.id.demo", "tipo": "graduacao", "valor": 50.00},
                        {"usuario": "@sol.demo", "tipo": "primeira_live", "valor": 3.00}],
             "bruto": 563.00, "retencoes": 0, "liquido": 563.00, "pago_em": "2026-12-15", "documento": "NF 12"}
        f.update(kw)
        return f

    def test_meses_pagos_entram_sem_duplicar_e_mes_do_app_volta_como_conflito(self):
        _, resp = self.post("fechamentos_historicos", {"fechamentos": [self.historico(), self.historico(recrutadora="ninguem")]})
        self.assertEqual(resp["criados"], ["fernanda 2026-11"])
        self.assertEqual(len(resp["erros"]), 1)
        self.assertEqual(resp["sem_id"], [{"recrutadora": "fernanda", "mes": "2026-11", "usuario": "@sem.id.demo", "tipo": "graduacao"}])
        _, resp = self.post("fechamentos_historicos", {"fechamentos": [self.historico(liquido=560.00)]})
        self.assertEqual(resp["atualizados"], ["fernanda 2026-11"])
        with system_context():
            c = RecruiterClosing.objects.get()
            self.assertEqual((c.state, c.source, str(c.net), c.lines.count()), ("pago", "historico", "560.00", 3))
            self.assertEqual(R.paid_ids(self.ag, "ativo"), {"7100000000000000001"})
            # um mês do app não é sobrescrito
            RecruiterClosing.objects.create(agency=self.ag, recruiter=self.fer, month="2026-12-01", source="app", state="fechado")
        _, resp = self.post("fechamentos_historicos", {"fechamentos": [self.historico(mes="2026-12")]})
        self.assertEqual(resp["criados"], [])
        self.assertEqual(resp["conflitos"][0]["mes"], "2026-12")

    def test_socias_completam_o_id_que_faltou(self):
        self.post("fechamentos_historicos", {"fechamentos": [self.historico()]})
        with system_context():
            line = RecruiterClosingLine.objects.get(username="@sem.id.demo")
        tela = Client()
        tela.force_login(self.admin)
        self.assertContains(tela.get("/gestao/recrutas/"), "criadores sem ID")
        tela.post("/gestao/recrutas/", {"a": "set_id", "linha": line.pk, "creator_id": "7100000000000000009", "mes": ""})
        with system_context():
            self.assertEqual(R.paid_ids(self.ag, "graduacao"), {"7100000000000000009"})

    # ------------------------------------------------------------ quem vê
    def test_so_as_socias_leem_os_dados_do_recrutamento(self):
        self.post("recrutas_mes", {"mes": "2026-12", "criadores": [recruta("7100000000000000001", "@luna.demo")]})
        self.post("fechamentos_historicos", {"fechamentos": [self.historico()]})
        for quem in (self.adri, self.gestora, self.financeiro):
            with as_user(quem):
                for model in (RecruitMonth, RecruitAttribution, RecruiterAgent, RecruiterClosing, RecruiterClosingLine):
                    self.assertEqual(model.objects.count(), 0, f"{quem} leu {model.__name__}")
        with as_user(self.admin):
            self.assertEqual(RecruitMonth.objects.count(), 1)
            self.assertEqual(RecruiterClosing.objects.count(), 1)
        tela = Client()
        for quem in (self.adri, self.gestora, self.financeiro):
            tela.force_login(quem)
            self.assertNotEqual(tela.get("/gestao/recrutas/").status_code, 200)
        tela.force_login(self.admin)
        self.assertEqual(tela.get("/gestao/recrutas/").status_code, 200)
