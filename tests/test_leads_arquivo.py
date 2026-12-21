"""Leads: arquivo depois de 30 dias livre, planilha do mês com 3 abas e limpeza dos dados pessoais depois de 12 meses
parado (decisões da Mariana de 21/12/2026). Só dados fictícios."""
import datetime as dt
from io import BytesIO

from django.test import Client
from django.utils import timezone
from openpyxl import load_workbook

from core.rls import as_user, system_context
from crm import leads as L
from crm.models import Lead, LeadAttendance, LeadContact, LeadEvent, LeadNote

from .test_leads import LeadsBase, lead_json


class ArquivoPlanilhaLimpezaTests(LeadsBase):
    def age(self, usuario, days):
        """Leva tudo o que aconteceu no lead `days` dias para trás (como se fosse antigo)."""
        d = dt.timedelta(days=days)
        with system_context():
            lead = Lead.objects.get(username=usuario)
            Lead.objects.filter(pk=lead.pk).update(created_at=lead.created_at - d)
            for a in LeadAttendance.objects.filter(lead=lead):
                LeadAttendance.objects.filter(pk=a.pk).update(
                    started_on=a.started_on - d, status_since=a.status_since - d, created_at=a.created_at - d,
                    last_activity_at=a.last_activity_at - d if a.last_activity_at else None,
                    first_contact_at=a.first_contact_at - d if a.first_contact_at else None,
                    lead_on=a.lead_on - d if a.lead_on else None)
            for e in LeadEvent.objects.filter(lead=lead):
                LeadEvent.objects.filter(pk=e.pk).update(at=e.at - d)
            for n in LeadNote.objects.filter(lead=lead):
                LeadNote.objects.filter(pk=n.pk).update(created_at=n.created_at - d)

    # ------------------------------------------------------------ parte 1: arquivo
    def test_lead_livre_sai_das_listas_das_recrutadoras_depois_de_30_dias(self):
        self.post(lead_json("@teste_recente"), lead_json("@teste_antigo"))
        with as_user(self.adri):
            L.update_attendance(self.lead("@teste_antigo"), self.adri, {"observacao": "Não respondeu."})
        # recente: "Novo" há 10 dias → livre há 2 dias. Antigo: parado há 50 dias → livre há 34 dias.
        self.age("@teste_recente", 10)
        self.age("@teste_antigo", 50)
        tela = Client()
        tela.force_login(self.fer)
        r = tela.get("/gestao/leads/livres/")
        self.assertContains(r, "@teste_recente")
        self.assertNotContains(r, "@teste_antigo")
        self.assertEqual(tela.get("/gestao/leads/livres/?arquivo=1").status_code, 404)  # o arquivo é só das sócias
        # sai também de Meus leads de quem atendia
        tela.force_login(self.adri)
        tela.get("/gestao/leads/")  # o aviso de leads novos do topo sai como lido
        r = tela.get("/gestao/leads/")
        self.assertContains(r, "@teste_recente")
        self.assertNotContains(r, "@teste_antigo")
        # o lead não some: cadastrar o mesmo @ mostra o histórico e deixa assumir
        tela.force_login(self.fer)
        r = tela.post("/gestao/leads/novo/", {"usuario": "@teste_antigo", "canal_origem": "instagram"})
        self.assertContains(r, "Já foi lead de Adrielly")
        # a sócia vê no Arquivo
        tela.force_login(self.admin)
        r = tela.get("/gestao/leads/livres/")
        self.assertContains(r, "Arquivo (1)")
        r = tela.get("/gestao/leads/livres/?arquivo=1")
        self.assertContains(r, "@teste_antigo")
        self.assertNotContains(r, "@teste_recente")
        # a rotina ainda reabre o lead do arquivo
        _, resp = self.post(lead_json("@teste_antigo", recrutadora="fernanda"))
        self.assertEqual(resp["reabertos"], ["@teste_antigo"])

    def test_prazo_do_arquivo_e_configuravel(self):
        self.post(lead_json("@teste_lead1"))
        self.age("@teste_lead1", 20)  # livre há 12 dias
        with system_context():
            self.assertEqual([l.username for l in L.free_leads(self.ag)], ["@teste_lead1"])
        with system_context():
            from core.models import AgencySettings

            AgencySettings.objects.filter(agency=self.ag).update(lead_free_visible_days=10)
        with system_context():
            self.assertEqual(L.free_leads(self.ag), [])
            self.assertEqual([l.username for l in L.free_leads(self.ag, archived=True)], ["@teste_lead1"])

    # ------------------------------------------------------------ parte 2: planilha
    def test_planilha_do_mes_tem_as_3_abas_e_so_o_que_aconteceu_no_mes(self):
        self.post(lead_json("@teste_deste_mes"), lead_json("@teste_antigo"))
        with as_user(self.adri):
            L.update_attendance(self.lead("@teste_deste_mes"), self.adri, {"status": "primeiro_contato", "observacao": "Mandei a Mensagem 1."})
        self.age("@teste_antigo", 120)
        tela = Client()
        tela.force_login(self.admin)
        mes = timezone.localdate().strftime("%Y-%m")
        r = tela.get(f"/gestao/leads/exportar/planilha/?mes={mes}")
        self.assertEqual(r.status_code, 200)
        self.assertIn(f"Leads_Hera_{mes}.xlsx", r["Content-Disposition"])
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Leads", "Atendimentos", "Histórico"])
        leads = [row for row in wb["Leads"].iter_rows(min_row=2, values_only=True)]
        self.assertEqual([row[0] for row in leads], ["@teste_deste_mes"])  # o antigo não entra no mês
        self.assertEqual(leads[0][3], "61999990000")  # a sócia exporta com o WhatsApp
        atts = list(wb["Atendimentos"].iter_rows(min_row=2, values_only=True))
        self.assertEqual([(a[0], a[12]) for a in atts], [("@teste_deste_mes", "Primeiro contato enviado")])
        self.assertIsNotNone(atts[0][10])  # 1º contato em
        hist = list(wb["Histórico"].iter_rows(min_row=2, values_only=True))
        self.assertIn(("@teste_deste_mes", "Observação", "Adrielly", None, "Mandei a Mensagem 1."), [h[1:] for h in hist])
        self.assertIn(("@teste_deste_mes", "Status", "Adrielly", "Novo", "Primeiro contato enviado"), [h[1:] for h in hist])
        # "Baixar tudo" traz os dois
        wb = load_workbook(BytesIO(tela.get("/gestao/leads/exportar/planilha/?mes=tudo").content))
        self.assertEqual({row[0] for row in wb["Leads"].iter_rows(min_row=2, values_only=True)}, {"@teste_deste_mes", "@teste_antigo"})

    def test_planilha_so_para_socias(self):
        tela = Client()
        tela.force_login(self.adri)
        self.assertEqual(tela.get("/gestao/leads/exportar/planilha/").status_code, 403)
        tela.force_login(self.gestora)
        self.assertNotEqual(tela.get("/gestao/leads/exportar/planilha/").status_code, 200)
        tela.force_login(self.admin)
        self.assertEqual(tela.get("/gestao/leads/exportar/planilha/?mes=2026-13").status_code, 404)

    def test_mes_sugerido(self):
        self.assertEqual(L.default_export_month(dt.date(2027, 1, 2)), dt.date(2026, 12, 1))
        self.assertEqual(L.default_export_month(dt.date(2027, 1, 10)), dt.date(2026, 12, 1))
        self.assertEqual(L.default_export_month(dt.date(2027, 1, 11)), dt.date(2027, 1, 1))

    # ------------------------------------------------------------ parte 3: limpeza
    def test_limpeza_dos_dados_pessoais_depois_de_12_meses_parado(self):
        self.post(lead_json("@teste_velho"), lead_json("@teste_quase"), lead_json("@teste_agenciado"))
        with as_user(self.adri):
            for u in ("@teste_velho", "@teste_quase"):
                L.update_attendance(self.lead(u), self.adri, {"status": "sem_resposta", "proximo_passo": "Tentar de novo",
                                                              "observacao": "Falou da filha."})
            L.update_attendance(self.lead("@teste_agenciado"), self.adri, {"status": "agenciado"})
        self.age("@teste_velho", 366)
        self.age("@teste_quase", 300)
        self.age("@teste_agenciado", 400)
        self.assertEqual(L.anonymize_stale(self.ag), 1)
        with system_context():
            velho = Lead.objects.get(username="@teste_velho")
            self.assertEqual((velho.name, velho.potential_reason, velho.anonymized_on), ("", "", timezone.localdate()))
            self.assertFalse(LeadContact.objects.filter(lead=velho).exists())
            self.assertFalse(LeadNote.objects.filter(lead=velho).exists())
            att = LeadAttendance.objects.get(lead=velho)
            self.assertEqual((att.summary, att.qualification, att.next_step, att.best_time), ("", "", "", ""))
            # ficam o @, o canal, as datas e o status
            self.assertEqual((velho.username, att.channel.code, att.status), ("@teste_velho", "julia", "sem_resposta"))
            self.assertTrue(LeadEvent.objects.filter(lead=velho, kind="dados_apagados", author__isnull=True).exists())
            # o de 300 dias e o agenciado ficam como estão
            for u in ("@teste_quase", "@teste_agenciado"):
                self.assertTrue(LeadContact.objects.filter(lead__username=u).exists(), u)
                self.assertEqual(Lead.objects.get(username=u).anonymized_on, None)
        # rodar de novo não faz nada
        self.assertEqual(L.anonymize_stale(self.ag), 0)
        # a ficha avisa
        tela = Client()
        tela.force_login(self.admin)
        self.assertContains(tela.get(f"/gestao/leads/{velho.pk}/"), "dados pessoais apagados em")

    def test_rotina_diaria_faz_a_limpeza(self):
        from django.core.management import call_command

        self.post(lead_json("@teste_velho"))
        self.age("@teste_velho", 400)
        from io import StringIO

        call_command("rotina_diaria", stdout=StringIO())
        with system_context():
            self.assertIsNotNone(Lead.objects.get(username="@teste_velho").anonymized_on)
