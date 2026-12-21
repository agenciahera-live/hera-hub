"""Performance das recrutadoras, etapa 4 (21/12/2026). Só dados inventados (.demo).

Origens (decisão da Mariana): receptivo (conta oficial e Julia), recrutamento ativo (conta da recrutadora, Instagram,
outro), indicação à parte, sem lead no app e outras origens.
"""
import datetime as dt
from io import BytesIO

from django.test import Client, TestCase
from openpyxl import load_workbook

from core.models import Membership
from core.rls import set_context, system_context
from crm import leads as L
from crm import performance as P
from crm import recruitment as R
from crm.models import Lead, LeadAttendance, LeadChannel, LeadContact, RecruiterAgent

from . import factories as F

ADRI, FER, PARC = "adri@perf.demo", "fer@perf.demo", "parceira@perf.demo"
OCT = (dt.date(2026, 10, 1), dt.date(2026, 10, 31))
TODAY = dt.date(2026, 12, 21)


def cid(n):
    return str(7300000000000000000 + n)


class PerformanceTests(TestCase):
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
        RecruiterAgent.objects.create(agency=cls.ag, kind="outra_origem", email=PARC, label="Parceira demo")
        L.ensure_channels(cls.ag)
        ch = {c.code: c for c in LeadChannel.objects.filter(agency=cls.ag)}
        # Adrielly: um lead da Julia (receptivo) com WhatsApp, que virou recruta em 15 dias
        cls.creator = F.creator(cls.ag, username="vira.recruta.demo", first_live_at=dt.date(2026, 10, 21))
        cls.creator.tiktok_id, cls.creator.joined_at = cid(1), dt.datetime(2026, 10, 20, 12, tzinfo=dt.timezone.utc)
        cls.creator.save(update_fields=["tiktok_id", "joined_at"])
        lead = Lead.objects.create(agency=cls.ag, username="@vira.recruta.demo", current_recruiter=cls.adri, creator=cls.creator,
                                   agenciado_on=dt.date(2026, 10, 20))
        LeadAttendance.objects.create(agency=cls.ag, lead=lead, channel=ch["julia"], origin="julia", recruiter=cls.adri,
                                      started_on=dt.date(2026, 10, 5), status_since=dt.date(2026, 10, 20), status="agenciado",
                                      reached_conversation=True, ended_on=dt.date(2026, 10, 20), end_reason="agenciado",
                                      first_contact_at=dt.datetime(2026, 10, 5, 15, tzinfo=dt.timezone.utc))
        LeadContact.objects.create(agency=cls.ag, lead=lead, whatsapp="61900000000")
        # Fernanda: um lead do Instagram (ativo) e um de indicação, que não viraram recruta
        for u, code in (("@insta.demo", "instagram"), ("@indica.demo", "indicacao")):
            ld = Lead.objects.create(agency=cls.ag, username=u, current_recruiter=cls.fer)
            LeadAttendance.objects.create(agency=cls.ag, lead=ld, channel=ch[code], origin="recrutadora", recruiter=cls.fer,
                                          started_on=dt.date(2026, 10, 8), status_since=dt.date(2026, 10, 8))
        # Backstage: o recruta da Adrielly com lead, um sem lead, e um de parceira
        R.receive_recruits(cls.ag, {"mes": "2026-10", "criadores": [
            {"creator_id": cid(1), "usuario": "@vira.recruta.demo", "convidado_por": ADRI, "entrou_em": "2026-10-20T12:00:00Z",
             "lives_no_mes": 8, "dias_validos_no_mes": 5, "diamantes_no_mes": 90000},
            {"creator_id": cid(2), "usuario": "@sem.lead.demo", "convidado_por": ADRI, "entrou_em": "2026-10-22T12:00:00Z",
             "lives_no_mes": 0},
            {"creator_id": cid(3), "usuario": "@da.parceira.demo", "convidado_por": PARC, "entrou_em": "2026-10-23T12:00:00Z",
             "lives_no_mes": 3}]})
        R.receive_evaluations(cls.ag, {"mes": "2026-10", "avaliados": [
            {"creator_id": cid(1), "gerente": "Adri Demo", "qualificado": True},
            {"creator_id": cid(2), "gerente": "Adri Demo", "qualificado": False}]})
        R.receive_recruits(cls.ag, {"mes": "2026-11", "criadores": [
            {"creator_id": cid(1), "usuario": "@vira.recruta.demo", "convidado_por": ADRI, "entrou_em": "2026-10-20T12:00:00Z",
             "dias_validos_no_mes": 3}]})
        set_context()

    def tearDown(self):
        set_context()

    def build(self, **kw):
        with system_context():
            return P.build(self.ag, *OCT, today=TODAY, **kw)

    def test_numeros_por_recrutadora_e_por_origem(self):
        d = self.build()
        self.assertEqual([r["name"] for r in d["by_recruiter"]], ["Adrielly", "Fernanda"])  # ordem fixa, por nome
        adri = d["by_recruiter"][0]
        self.assertEqual((adri["t"]["recrutas"], adri["origins"]["receptivo"], adri["origins"]["sem_lead"]), (2, 1, 1))
        self.assertEqual((adri["t"]["primeira_live"], adri["t"]["qualificados"], adri["t"]["graduados"]), (1, 1, 1))
        self.assertEqual(adri["conversion"], 100)  # 1 lead, virou recruta em 15 dias
        self.assertEqual(adri["first_live_3d"]["pct"], 100)
        self.assertEqual(adri["qualified"], {"n": 1, "of": 2, "pct": 50})
        self.assertEqual(adri["retention"]["pct"], 100)  # 3 dias válidos em novembro
        self.assertEqual(adri["hours_first_contact"] is not None, True)
        fer = d["by_recruiter"][1]
        self.assertEqual((fer["t"]["leads"], fer["conversion"], fer["t"]["recrutas"]), (2, 0, 0))
        origins = {(m["name"], m["origin"]) for m in d["matrix"]}
        self.assertIn(("Fernanda", "Recrutamento ativo"), origins)
        self.assertIn(("Fernanda", "Indicação"), origins)  # indicação fora do recrutamento ativo
        self.assertIn(("—", "Outras origens (parceiras e Ana)"), origins)
        self.assertEqual(d["agency"]["qualified"]["pct"], 50)

    def test_filtros_e_grafico(self):
        d = self.build(recruiter_id=self.fer.pk)
        self.assertEqual([r["name"] for r in d["by_recruiter"]], ["Fernanda"])
        self.assertFalse(any(m["origin"].startswith("Outras") for m in d["matrix"]))
        d = self.build(origin="receptivo")
        self.assertEqual({m["origin"] for m in d["matrix"]}, {"Recrutamento receptivo (leads recebidos com telefone)"})
        d = self.build()
        self.assertEqual([s["key"] for s in d["chart"]["series"]], ["receptivo"])  # só a Adrielly tinha WhatsApp
        self.assertEqual(len(d["weeks"]), 5)  # todas as semanas do período, mesmo as vazias
        week = next(w for w in d["weeks"] if w["week"] == dt.date(2026, 10, 5))
        self.assertEqual(week["values"]["receptivo"], {"leads": 1, "conv": 1, "pct": 100})
        self.assertIsNone(d["weeks"][0]["values"]["receptivo"]["pct"])

    def test_conversao_em_andamento(self):
        with system_context():
            d = P.build(self.ag, dt.date(2026, 12, 1), dt.date(2026, 12, 21), today=TODAY)
        self.assertTrue(d["still_open"])
        self.assertFalse(self.build()["still_open"])

    def test_tela_planilha_e_quem_ve(self):
        tela = Client()
        for quem in (self.adri, self.gestora):
            tela.force_login(quem)
            self.assertNotEqual(tela.get("/gestao/performance/").status_code, 200)
            self.assertNotEqual(tela.get("/gestao/performance/planilha/").status_code, 200)
        tela.force_login(self.admin)
        r = tela.get("/gestao/performance/?de=2026-10-01&ate=2026-10-31")
        self.assertContains(r, "Performance das recrutadoras")
        self.assertContains(r, "Recrutamento ativo")
        self.assertContains(r, "<svg", html=False)
        self.assertNotContains(r, "61900000000")  # sem telefone
        r = tela.get("/gestao/performance/planilha/?de=2026-10-01&ate=2026-10-31")
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames[:6], ["Por recrutadora", "Indicadores", "Recrutadora x origem", "Semanas", "Funil", "Andamento"])
        self.assertEqual(tela.get("/gestao/painel/").status_code, 200)
        self.assertContains(tela.get("/gestao/painel/"), "Recrutamento dos últimos 7 dias")
