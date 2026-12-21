"""Fechamento das recrutadoras, etapa 3 (21/12/2026): os casos do arquivo de regras, com nomes e IDs inventados.

As datas dos meses usados (ago a nov/2026) já passaram, então esses meses ficam "aguardando o OK" e o OK funciona.
"""
import datetime as dt
from decimal import Decimal

from django.test import Client, TestCase

from core.models import Membership
from core.rls import as_user, set_context, system_context
from crm import closing as CL
from crm import recruitment as R
from crm.models import CommissionRule, RecruiterAgent, RecruiterClosing, RecruiterContract, RecruitMonth
from crm.statement_pdf import render
from data import port

from . import factories as F

ADRI, FER, HERA = "adri@recruta.demo", "fer@recruta.demo", "principal@hera.demo"
D = Decimal


def cid(n):
    return str(7200000000000000000 + n)


class FechamentoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.admin = F.user(role="admin", ag=cls.ag, first_name="Mariana")
        cls.adri = F.user(ag=cls.ag, first_name="Adrielly", last_name="Demo")
        cls.fer = F.user(ag=cls.ag, first_name="Fernanda", last_name="Demo")
        Membership.objects.create(user=cls.adri, agency=cls.ag, role="recrutadora", lead_code="adrielly")
        Membership.objects.create(user=cls.fer, agency=cls.ag, role="recrutadora", lead_code="fernanda")
        cls.gestora = F.user(role="gestora", ag=cls.ag)
        cls.financeiro = F.user(role="financeiro", ag=cls.ag)
        cls.chave = port.new_key(cls.ag, by=cls.admin)
        RecruiterAgent.objects.create(agency=cls.ag, kind="recrutadora", email=ADRI, manager_name="Adri Demo", recruiter=cls.adri)
        RecruiterAgent.objects.create(agency=cls.ag, kind="recrutadora", email=FER, manager_name="Fer Demo", recruiter=cls.fer)
        RecruiterAgent.objects.create(agency=cls.ag, kind="conta_principal", email=HERA, manager_name="Agência Demo")
        RecruiterContract.objects.create(agency=cls.ag, recruiter=cls.adri, kind="rpa", statement_name="Adrielly Demo Teste",
                                         start_on=dt.date(2026, 11, 5), fixed=D("500"))
        RecruiterContract.objects.create(agency=cls.ag, recruiter=cls.fer, kind="mei", statement_name="Fernanda Demo Teste",
                                         start_on=dt.date(2026, 8, 10), fixed=D("500"),
                                         payment_terms="Pagamento até o dia 20 do mês seguinte (cl. 5.2).")
        # nos testes, a mesma regra vale desde agosto (os meses de teste já passaram)
        CommissionRule.objects.create(agency=cls.ag, valid_from=dt.date(2026, 8, 1), aditivo_signed=True)
        set_context()

    def tearDown(self):
        set_context()

    # ------------------------------------------------------------ ajudas
    def recruits(self, mes, rows):
        with system_context():
            out = R.receive_recruits(self.ag, {"mes": mes, "criadores": rows})
        self.assertEqual(out["erros"], [])

    def evals(self, mes, rows):
        with system_context():
            out = R.receive_evaluations(self.ag, {"mes": mes, "avaliados": rows})
        self.assertEqual(out["erros"], [])

    @staticmethod
    def r(n, joined, email=ADRI, lives=10, valid=5, diamonds=1000, usuario=None):
        return {"creator_id": cid(n), "usuario": usuario or f"@c{n}.demo", "convidado_por": email, "entrou_em": joined,
                "lives_no_mes": lives, "dias_validos_no_mes": valid, "diamantes_no_mes": diamonds}

    @staticmethod
    def e(n, gerente="Adri Demo", qualified=True, joined="2026-11-01", usuario=None):
        return {"creator_id": cid(n), "usuario": usuario or f"@c{n}.demo", "gerente": gerente, "entrou_em": joined,
                "dias_validos_14d": 5 if qualified else 2, "qualificado": qualified}

    def compute(self, who, month):
        with system_context():
            return CL.compute(self.ag, who, month)

    def ok(self, who, month):
        with as_user(self.admin):
            return CL.approve(self.ag, who, month, self.admin)

    # ------------------------------------------------------------ comissão 1
    def test_faixa_marginal_da_primeira_live(self):
        with system_context():
            rule = CL.rule_for(self.ag, dt.date(2026, 12, 1))
        for n, valor in ((14, "0.00"), (15, "3.00"), (19, "15.00"), (30, "48.00"), (35, "73.00"), (50, "148.00")):
            self.assertEqual(CL.c1_total(n, rule), D(valor), n)
        self.assertEqual([CL.c1_unit(p, rule) for p in (14, 15, 30, 31)], [D("0.00"), D("3.00"), D("3.00"), D("5.00")])

    def test_so_conta_quem_entrou_e_fez_live_no_mesmo_mes_em_utc(self):
        self.recruits("2026-10", [self.r(1, "2026-09-30T21:16:00-03:00", email=FER),  # 01/10 UTC: conta em outubro
                                  self.r(2, "2026-10-10T12:00:00Z", email=FER, lives=0),  # entrou sem LIVE: não conta
                                  self.r(3, "2026-09-20T12:00:00Z", email=FER)])  # entrou antes: não é recruta do mês
        s = self.compute(self.fer, dt.date(2026, 10, 1))
        self.assertEqual((s["c1_n"], [x["tiktok_id"] for x in s["c1_lines"]]), (1, [cid(1)]))
        self.assertIn("@c2.demo", " ".join(s["notes"]))
        self.recruits("2026-09", [self.r(3, "2026-09-20T12:00:00Z", email=FER)])
        self.assertEqual(self.compute(self.fer, dt.date(2026, 9, 1))["c1_n"], 1)  # @c1 não é de setembro

    # ------------------------------------------------------------ caso da Adrielly (novembro/2026)
    def test_adrielly_novembro_igual_ao_que_foi_pago(self):
        self.recruits("2026-11", [self.r(1, "2026-11-11T15:00:00Z", lives=60, valid=17, diamonds=83731),
                                  self.r(2, "2026-11-14T15:00:00Z", lives=18, valid=7, diamonds=2211)])
        self.evals("2026-11", [self.e(1, joined="2026-11-11"), self.e(2, joined="2026-11-14")])
        s = self.compute(self.adri, dt.date(2026, 11, 1))
        got = {k: s[k] for k in ("fixed", "c1", "c2", "c3", "gross", "inss", "irrf_base", "irrf", "iss", "net")}
        self.assertEqual(got, {"fixed": D("433.33"), "c1": D("0.00"), "c2": D("20.00"), "c3": D("50.00"), "gross": D("503.33"),
                               "inss": D("55.37"), "irrf_base": D("447.96"), "irrf": D("0.00"), "iss": D("0.00"), "net": D("447.96")})
        self.assertEqual(s["fraction"], "26/30")

    def test_exemplo_do_contrato_128_e_628(self):
        self.recruits("2026-12", [self.r(i, "2026-12-03T12:00:00Z", diamonds=90000 if i == 1 else 1000) for i in range(1, 21)])
        self.evals("2026-12", [self.e(i, joined="2026-11-25") for i in range(101, 107)])
        with system_context():  # os 6 avaliados entraram em novembro, com o convite da Adrielly
            R.receive_recruits(self.ag, {"mes": "2026-11", "criadores": [self.r(i, "2026-11-25T12:00:00Z") for i in range(101, 107)]})
        s = self.compute(self.adri, dt.date(2026, 12, 1))
        self.assertEqual((s["c1"], s["c2"], s["c3"]), (D("18.00"), D("60.00"), D("50.00")))
        self.assertEqual((s["c1"] + s["c2"] + s["c3"], s["gross"]), (D("128.00"), D("628.00")))
        self.assertEqual((s["inss"], s["net"]), (D("69.08"), D("558.92")))  # RPA: INSS 11%, IRRF isento

    def test_fernanda_mei_sem_retencao(self):
        self.recruits("2026-10", [self.r(1, "2026-10-05T12:00:00Z", email=FER)])
        s = self.compute(self.fer, dt.date(2026, 10, 1))
        self.assertEqual((s["inss"], s["irrf"], s["iss"], s["net"]), (D("0.00"), D("0.00"), D("0.00"), s["gross"]))
        self.assertEqual(s["fixed"], D("500.00"))

    # ------------------------------------------------------------ comissão 2
    def test_comissao_2_pelo_selo_e_pelo_gerente(self):
        self.recruits("2026-11", [self.r(1, "2026-11-02T12:00:00Z"), self.r(5, "2026-11-03T12:00:00Z", email=HERA)])
        self.evals("2026-11", [self.e(1), self.e(2, gerente="Fer Demo"), self.e(3, qualified=False),
                               self.e(5, gerente="Agência Demo")])
        s = self.compute(self.adri, dt.date(2026, 11, 1))
        self.assertEqual([x["tiktok_id"] for x in s["c2_lines"]], [cid(1)])  # @c2 é da Fernanda; @c3 não qualificou
        self.assertTrue(any("Agência Demo" in b for b in s["blockers"]))  # conta principal sem confirmação trava o OK
        with system_context():
            att = R.RecruitAttribution.objects.get(tiktok_id=cid(5))
        with as_user(self.admin):
            R.confirm(att, self.admin, self.adri.pk)
        s = self.compute(self.adri, dt.date(2026, 11, 1))
        self.assertEqual({x["tiktok_id"] for x in s["c2_lines"]}, {cid(1), cid(5)})
        self.assertTrue(next(x for x in s["evaluated"] if x["tiktok_id"] == cid(5))["dagger"])
        self.assertEqual(s["blockers"], [])

    # ------------------------------------------------------------ comissão 3
    def test_graduacao_dentro_de_um_mes_sem_somar_e_com_o_mes_inteiro(self):
        self.recruits("2026-10", [self.r(1, "2026-10-14T12:00:00Z", email=FER, diamonds=40000),
                                  self.r(2, "2026-10-03T12:00:00Z", email=FER, diamonds=1000)])
        self.recruits("2026-11", [self.r(1, "2026-10-14T12:00:00Z", email=FER, diamonds=45000)])
        self.assertEqual(self.compute(self.fer, dt.date(2026, 11, 1))["c3"], D("0.00"))  # 40 mil + 45 mil não somam
        # entrada 14/10: o 90º dia é 11/01, e janeiro conta inteiro; entrada 03/10: o 90º dia é 31/12, janeiro fica fora
        self.assertEqual(dt.date(2026, 10, 14) + dt.timedelta(days=89), dt.date(2027, 1, 11))
        self.recruits("2027-01", [self.r(1, "2026-10-14T12:00:00Z", email=FER, diamonds=80000),
                                  self.r(2, "2026-10-03T12:00:00Z", email=FER, diamonds=95000)])
        with system_context():
            from crm.models import TaxYear

            TaxYear.objects.create(agency=self.ag, year=2027, inss_ceiling=D("8475.55"), irrf_brackets=[[None, 0, 0]])
        s = self.compute(self.fer, dt.date(2027, 1, 1))
        self.assertEqual([x["tiktok_id"] for x in s["c3_lines"]], [cid(1)])

    # ------------------------------------------------------------ OK, uma vez só, compensação
    def test_ok_guarda_o_mes_e_a_correcao_vai_para_o_mes_seguinte(self):
        self.recruits("2026-10", [self.r(1, "2026-10-05T12:00:00Z", email=FER)])
        self.evals("2026-10", [self.e(1, gerente="Fer Demo")])
        self.recruits("2026-11", [self.r(9, "2026-11-05T12:00:00Z", email=FER)])
        self.evals("2026-11", [self.e(9, gerente="Fer Demo")])
        closing = self.ok(self.fer, dt.date(2026, 10, 1))
        self.assertEqual((closing.state, closing.net), ("fechado", D("510.00")))  # fixo 500 + C1 0 (N = 1) + C2 10
        with self.assertRaises(R.LeadError):
            self.ok(self.fer, dt.date(2026, 10, 1))  # não tem segundo OK
        # depois do OK, o Backstage passa a mostrar outro qualificado em outubro
        self.evals("2026-10", [self.e(1, gerente="Fer Demo"), self.e(2, gerente="Fer Demo")])
        with system_context():
            self.assertEqual(RecruiterClosing.objects.get(pk=closing.pk).net, D("510.00"))  # outubro não muda
        nov = self.compute(self.fer, dt.date(2026, 11, 1))
        self.assertEqual([(c["kind"], c["tiktok_id"], c["value"]) for c in nov["compensations"]], [("ativo", cid(2), D("10.00"))])
        self.ok(self.fer, dt.date(2026, 11, 1))
        dec = self.compute(self.fer, dt.date(2026, 12, 1))
        self.assertEqual(dec["compensations"], [])  # a compensação não se repete
        with system_context():
            self.assertEqual(R.paid_ids(self.ag, "ativo"), {cid(1), cid(2), cid(9)})

    def test_quem_ja_recebeu_nao_recebe_de_novo_nem_trocando_de_arroba(self):
        self.recruits("2026-10", [self.r(1, "2026-10-05T12:00:00Z", email=FER, diamonds=85000)])
        self.evals("2026-10", [self.e(1, gerente="Fer Demo")])
        self.ok(self.fer, dt.date(2026, 10, 1))
        self.recruits("2026-11", [self.r(1, "2026-10-05T12:00:00Z", email=FER, diamonds=90000, usuario="@novo.nome.demo")])
        self.evals("2026-11", [self.e(1, gerente="Fer Demo", usuario="@novo.nome.demo")])
        nov = self.compute(self.fer, dt.date(2026, 11, 1))
        self.assertEqual((nov["c2"], nov["c3"]), (D("0.00"), D("0.00")))

    def test_historico_pago_conta_como_ja_pago(self):
        with system_context():
            R.receive_history(self.ag, {"fechamentos": [{"recrutadora": "fernanda", "mes": "2026-09", "estado": "pago", "fixo": 500,
                                                         "linhas": [{"creator_id": cid(1), "tipo": "ativo", "valor": 10}],
                                                         "bruto": 510, "liquido": 510}]})
        self.evals("2026-10", [self.e(1, gerente="Fer Demo")])
        self.assertEqual(self.compute(self.fer, dt.date(2026, 10, 1))["c2"], D("0.00"))
        with as_user(self.admin), self.assertRaises(R.LeadError):
            CL.approve(self.ag, self.fer, dt.date(2026, 9, 1), self.admin)  # mês pago fora do app não é recalculado

    def test_ja_pagos_antes_do_app_nao_recebem_de_novo(self):
        """Decisão de 21/12/2026: os fechamentos antigos ficam fora do app; a lista só impede pagar de novo."""
        from web.admin import PaidBeforeAppForm

        c = F.creator(self.ag, username="ja.pago.demo")
        form = PaidBeforeAppForm(data={"recruiter": self.fer.pk, "kind": "ativo", "username": "@Ja.Pago.Demo"})
        form._agency = self.ag
        with as_user(self.admin):
            self.assertTrue(form.is_valid(), form.errors)
            obj = form.save(commit=False)
            obj.agency, obj.tiktok_id = self.ag, form.cleaned_data["tiktok_id"]
            obj.save()
        self.assertEqual(obj.tiktok_id, c.tiktok_id)  # achado pelo @ na base de criadores
        form = PaidBeforeAppForm(data={"recruiter": self.fer.pk, "kind": "ativo", "username": "@nao.existe.demo"})
        form._agency = self.ag
        with as_user(self.admin):
            self.assertFalse(form.is_valid())  # sem o @ na base: pede o ID
        self.evals("2026-12", [{"creator_id": c.tiktok_id, "usuario": "@ja.pago.demo", "gerente": "Fer Demo",
                                "entrou_em": "2026-11-20", "dias_validos_14d": 6, "qualificado": True}])
        self.assertEqual(self.compute(self.fer, dt.date(2026, 12, 1))["c2"], D("0.00"))

    def test_transicao_de_dezembro_com_comissao_2_manual(self):
        self.recruits("2026-11", [self.r(50, "2026-11-02T12:00:00Z", email=FER)])
        self.evals("2026-11", [self.e(50, gerente="Fer Demo")])
        with as_user(self.admin):
            for n in range(1, 5):
                CL.add_adjustment(self.ag, self.fer, dt.date(2026, 11, 1), self.admin,
                                  {"tipo": "ativo", "creator_id": cid(n), "usuario": f"@t{n}.demo", "motivo": "Transição: avaliação de outubro"})
            with self.assertRaises(R.LeadError):
                CL.add_adjustment(self.ag, self.fer, dt.date(2026, 11, 1), self.admin, {"tipo": "valor", "valor": "5", "motivo": ""})
        s = self.compute(self.fer, dt.date(2026, 11, 1))
        self.assertEqual(s["c2"], D("50.00"))  # 4 da transição + 1 do mês
        self.ok(self.fer, dt.date(2026, 11, 1))
        with system_context():
            self.assertTrue({cid(n) for n in range(1, 5)} <= R.paid_ids(self.ag, "ativo"))

    def test_excluir_uma_comissao_no_mes(self):
        """Pedido de 21/12/2026: a graduação que a agência completou não gera comissão; a que o criador fez sozinho
        gera. A exclusão vale só no mês e aparece no demonstrativo com o motivo."""
        self.recruits("2026-11", [self.r(1, "2026-11-11T15:00:00Z", diamonds=83731, usuario="@completada.demo"),
                                  self.r(2, "2026-11-12T15:00:00Z", usuario="@outro.demo")])
        self.evals("2026-11", [self.e(1, usuario="@completada.demo"), self.e(2, usuario="@outro.demo")])
        with as_user(self.admin):
            CL.add_adjustment(self.ag, self.adri, dt.date(2026, 11, 1), self.admin,
                              {"tipo": "excluir_graduacao", "usuario": "@completada.demo",
                               "motivo": "Os 80 mil foram completados pela agência"})
            CL.add_adjustment(self.ag, self.adri, dt.date(2026, 11, 1), self.admin,
                              {"tipo": "excluir_ativo", "usuario": "@outro.demo", "motivo": "Teste de exclusão"})
            with self.assertRaises(R.LeadError):  # a mesma exclusão duas vezes
                CL.add_adjustment(self.ag, self.adri, dt.date(2026, 11, 1), self.admin,
                                  {"tipo": "excluir_ativo", "usuario": "@outro.demo", "motivo": "de novo"})
            with self.assertRaises(R.LeadError):  # sem @ nem ID
                CL.add_adjustment(self.ag, self.adri, dt.date(2026, 11, 1), self.admin, {"tipo": "excluir_ativo", "motivo": "x"})
        s = self.compute(self.adri, dt.date(2026, 11, 1))
        self.assertEqual((s["c3"], s["c2"]), (D("0.00"), D("10.00")))
        self.assertEqual({(x["kind"], x["username"]) for x in s["excluded"]},
                         {("graduacao", "@completada.demo"), ("ativo", "@outro.demo")})
        with system_context():
            pdf = render(CL.snapshot_of(CL.compute(self.ag, self.adri, dt.date(2026, 11, 1))), draft=True)
        self.assertEqual(pdf[:4], b"%PDF")
        # o criador que graduou sozinho dentro dos 90 dias gera a comissão no mês em que graduou
        self.recruits("2026-12", [self.r(3, "2026-11-29T12:00:00Z", email=FER, diamonds=86000, usuario="@sozinho.demo")])
        dec = self.compute(self.fer, dt.date(2026, 12, 1))
        self.assertEqual([x["username"] for x in dec["c3_lines"]], ["@sozinho.demo"])
        self.assertEqual(dec["c3"], D("50.00"))

    def test_percentual_sobre_o_subtotal(self):
        self.recruits("2026-10", [self.r(1, "2026-10-05T12:00:00Z", email=FER)])
        self.evals("2026-10", [self.e(1, gerente="Fer Demo")])
        with as_user(self.admin):
            CL.add_adjustment(self.ag, self.fer, dt.date(2026, 10, 1), self.admin,
                              {"tipo": "percentual", "percentual": "15", "motivo": "LIVE FEST: inscrições"})
        s = self.compute(self.fer, dt.date(2026, 10, 1))
        self.assertEqual((s["subtotal"], s["adjustments"][0]["value"], s["gross"]), (D("510.00"), D("76.50"), D("586.50")))

    def test_meses_antes_da_primeira_regra_ficam_fora_do_app(self):
        """Na Hera a primeira regra vale desde 12/2026: novembro foi pago fora do app e não aparece para o OK."""
        with system_context():
            CommissionRule.objects.filter(agency=self.ag, valid_from=dt.date(2026, 8, 1)).delete()
            self.assertEqual(CL.first_month(self.ag), dt.date(2026, 12, 1))
            self.assertEqual(CL.month_overview(self.ag, dt.date(2026, 11, 1)), [])
            self.assertTrue(all(r["month"] >= dt.date(2026, 12, 1) for r in CL.history(self.ag)))
        with as_user(self.admin), self.assertRaises(R.LeadError):
            CL.approve(self.ag, self.fer, dt.date(2026, 11, 1), self.admin)
        tela = Client()
        tela.force_login(self.admin)
        r = tela.get("/gestao/fechamento/")
        self.assertNotContains(r, "Não há regra das comissões")
        self.assertNotContains(r, "2.026")

    def test_ok_travado_sem_os_dados_do_mes(self):
        s = self.compute(self.fer, dt.date(2026, 10, 1))
        self.assertEqual(len(s["blockers"]), 2)
        with as_user(self.admin), self.assertRaises(R.LeadError):
            CL.approve(self.ag, self.fer, dt.date(2026, 10, 1), self.admin)

    # ------------------------------------------------------------ regra nova, telas e quem vê
    def test_regra_nova_sem_aditivo_e_recusada(self):
        from web.admin import CommissionRuleForm

        form = CommissionRuleForm(data={"valid_from": "2027-02-01", "c1_free_until": 14, "c1_mid_until": 30, "c1_mid_value": "3",
                                        "c1_high_value": "5", "c2_value": "10", "c3_value": "50", "c3_diamonds": 80000,
                                        "c3_window_days": 90, "aditivo_signed": False})
        self.assertFalse(form.is_valid())
        self.assertIn("aditivos assinados", str(form.errors))

    def test_pdf_e_quem_ve(self):
        self.recruits("2026-10", [self.r(1, "2026-10-05T12:00:00Z", email=FER)])
        self.evals("2026-10", [self.e(1, gerente="Fer Demo")])
        tela = Client()
        # antes do OK: a recrutadora não vê; a sócia vê a prévia
        tela.force_login(self.fer)
        self.assertNotContains(tela.get("/gestao/meu-painel/?mes=2026-10"), "Baixar PDF")
        self.assertEqual(tela.get("/gestao/meus-demonstrativos/2026-10/pdf/").status_code, 404)
        tela.force_login(self.admin)
        r = tela.get(f"/gestao/fechamento/{self.fer.pk}/2026-10/")
        self.assertContains(r, "Dar o OK das sócias")
        r = tela.get(f"/gestao/fechamento/{self.fer.pk}/2026-10/pdf/")
        self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"))
        self.assertIn("PREVIA", r["Content-Disposition"])
        tela.post(f"/gestao/fechamento/{self.fer.pk}/2026-10/", {"a": "ok"})
        # depois do OK: a Fernanda baixa o dela; a Adrielly não vê o da Fernanda
        tela.force_login(self.fer)
        self.assertContains(tela.get("/gestao/meu-painel/?mes=2026-10"), "Baixar PDF")
        r = tela.get("/gestao/meus-demonstrativos/2026-10/pdf/")
        self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"))
        self.assertIn("Fechamento_Fernanda_Teste_Out-2026.pdf", r["Content-Disposition"])
        tela.force_login(self.adri)
        self.assertEqual(tela.get("/gestao/meus-demonstrativos/2026-10/pdf/").status_code, 404)
        for quem in (self.adri, self.gestora, self.financeiro):
            tela.force_login(quem)
            self.assertNotEqual(tela.get("/gestao/fechamento/").status_code, 200, quem)
            self.assertNotEqual(tela.get(f"/gestao/fechamento/{self.fer.pk}/2026-10/pdf/").status_code, 200, quem)
            with as_user(quem):
                self.assertEqual(RecruiterClosing.objects.count(), 0)
                self.assertEqual(RecruiterContract.objects.count(), 0)
        # pago
        tela.force_login(self.admin)
        tela.post(f"/gestao/fechamento/{self.fer.pk}/2026-10/", {"a": "pago", "pago_em": "2026-11-18", "documento": "NF 7"})
        with system_context():
            c = RecruiterClosing.objects.get(recruiter=self.fer, month="2026-10-01")
        self.assertEqual((c.state, c.document), ("pago", "NF 7"))
        self.assertEqual(tela.get("/gestao/fechamento/").status_code, 200)

    def test_pdf_do_rpa_e_sem_documento_pessoal(self):
        self.recruits("2026-11", [self.r(1, "2026-11-11T15:00:00Z", lives=60, valid=17, diamonds=83731)])
        self.evals("2026-11", [self.e(1, joined="2026-11-11")])
        with system_context():
            snap = CL.snapshot_of(CL.compute(self.ag, self.adri, dt.date(2026, 11, 1)))
        pdf = render(snap, draft=True)
        self.assertEqual(pdf[:4], b"%PDF")
        self.assertNotIn("cpf", json_text(snap).lower())


def json_text(d):
    import json

    return json.dumps(d, ensure_ascii=False)
