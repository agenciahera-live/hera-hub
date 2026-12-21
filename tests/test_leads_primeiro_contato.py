"""Leads, especificação v4 (21/12/2026): status "Primeiro contato enviado" e o tempo até o primeiro contato.

Critério de aceite 13 da especificação: o status protege o lead pela regra dos 15 dias, o lead sai de "Novo" e o
Painel dos leads mostra quantos tiveram o primeiro contato e o tempo médio até ele. Só dados fictícios.
"""
import datetime as dt

from django.test import Client
from django.utils import timezone

from core.models import AgencySettings
from core.rls import as_user, system_context
from crm import leads as L
from crm.models import LeadAttendance
from data import importer

from .test_import import row, xlsx
from .test_leads import LeadsBase, lead_json


class PrimeiroContatoTests(LeadsBase):
    def test_status_aparece_na_tela_e_protege_como_em_conversa(self):
        self.post(lead_json())
        lead = self.lead("@teste_lead1")
        tela = Client()
        tela.force_login(self.adri)
        r = tela.get(f"/gestao/leads/{lead.pk}/")
        self.assertContains(r, 'value="primeiro_contato"')
        self.assertContains(r, "Primeiro contato enviado")
        with as_user(self.adri):
            L.update_attendance(lead, self.adri, {"status": "primeiro_contato"})
        st = AgencySettings.objects.get(agency=self.ag)
        hoje = timezone.localdate()
        lead = self.lead("@teste_lead1")
        att = L.current(lead)
        self.assertEqual(att.status, "primeiro_contato")
        # protegido pelos 15 dias da última atividade (o 15º dia ainda protege), livre no dia seguinte
        self.assertEqual(L.situation(lead, st, today=hoje + dt.timedelta(days=st.lead_active_days)), L.EM_ATENDIMENTO)
        self.assertEqual(L.situation(lead, st, today=hoje + dt.timedelta(days=st.lead_active_days + 1)), L.LIVRE)
        # saiu de "Novo": não conta mais no contador de leads novos
        self.assertEqual(L.new_count(self.adri, self.ag), 0)
        # a leitura de volta da rotina mostra o status novo
        self.assertEqual(self.read("@teste_lead1")["status"], "primeiro_contato")

    def test_primeiro_contato_e_gravado_uma_vez_so_e_so_pela_recrutadora(self):
        self.post(lead_json())
        att = L.current(self.lead("@teste_lead1"))
        self.assertIsNone(att.first_contact_at)
        # a rotina reenviando o lead não conta como contato
        self.post(lead_json(resumo_conversa="[Julia] Reenvio."))
        self.assertIsNone(L.current(self.lead("@teste_lead1")).first_contact_at)
        # observação e próximo contato sem mudar o status também não
        with as_user(self.adri):
            L.update_attendance(self.lead("@teste_lead1"), self.adri, {"observacao": "Vou chamar amanhã."})
        self.assertIsNone(L.current(self.lead("@teste_lead1")).first_contact_at)
        # passar direto para "Em conversa" conta como o primeiro contato
        with as_user(self.adri):
            L.update_attendance(self.lead("@teste_lead1"), self.adri, {"status": "em_conversa"})
        primeiro = L.current(self.lead("@teste_lead1")).first_contact_at
        self.assertIsNotNone(primeiro)
        # mudanças seguintes não trocam a data
        with as_user(self.adri):
            L.update_attendance(self.lead("@teste_lead1"), self.adri, {"status": "sem_resposta"})
            L.update_attendance(self.lead("@teste_lead1"), self.adri, {"status": "novo"})
            L.update_attendance(self.lead("@teste_lead1"), self.adri, {"status": "primeiro_contato"})
        self.assertEqual(L.current(self.lead("@teste_lead1")).first_contact_at, primeiro)

    def test_agenciado_pela_base_de_criadores_nao_conta_como_primeiro_contato(self):
        self.post(lead_json("@luna.demo"))
        with system_context():
            batch = importer.create_preview(self.ag, xlsx([row()]), "Dados do criador 2026_05_20 10_05 UTC+0.xlsx")
            importer.commit(batch)
            att = LeadAttendance.objects.get(lead__username="@luna.demo")
        self.assertEqual(att.end_reason, "agenciado")
        self.assertIsNone(att.first_contact_at)

    def test_painel_conta_o_primeiro_contato_e_a_media_de_horas(self):
        self.post(lead_json("@teste_a"), lead_json("@teste_b"), lead_json("@teste_c"))
        with as_user(self.adri):
            L.update_attendance(self.lead("@teste_a"), self.adri, {"status": "primeiro_contato"})
            L.update_attendance(self.lead("@teste_b"), self.adri, {"status": "em_conversa"})
        with system_context():  # o lead A chegou 2h antes do contato; o B, 6h antes → média de 4h
            for usuario, horas in (("@teste_a", 2), ("@teste_b", 6)):
                a = LeadAttendance.objects.get(lead__username=usuario)
                LeadAttendance.objects.filter(pk=a.pk).update(created_at=a.first_contact_at - dt.timedelta(hours=horas))
            hoje = timezone.localdate()
            p = L.panel(self.ag, hoje - dt.timedelta(days=30), hoje)
        (canal, rec), r = p["rows"][0]
        self.assertEqual((canal, rec, r["atendidos"], r["primeiro_contato"], r["horas_1o"]), ("Julia", "Adrielly", 3, 2, 4))
        tela = Client()
        tela.force_login(self.admin)
        resp = tela.get("/gestao/leads/painel/")
        self.assertContains(resp, "Tempo até o 1º contato")
        self.assertContains(resp, '<td class="num">4h</td>', html=False)

    def test_preenchimento_dos_atendimentos_antigos_pelo_historico(self):
        """A migração crm/0029 usa a primeira saída de "Novo" feita pela recrutadora (evento com autora)."""
        import importlib

        from django.apps import apps as django_apps
        from django.db import connection

        self.post(lead_json())
        with as_user(self.adri):
            L.update_attendance(self.lead("@teste_lead1"), self.adri, {"status": "em_conversa"})
        with system_context():
            att = LeadAttendance.objects.get(lead__username="@teste_lead1")
            esperado = att.events.filter(kind="status").get().at
            LeadAttendance.objects.filter(pk=att.pk).update(first_contact_at=None)
        mig = importlib.import_module("crm.migrations.0029_primeiro_contato_dos_leads")
        with connection.schema_editor() as editor:
            mig.forward(django_apps, editor)
        with system_context():
            self.assertEqual(LeadAttendance.objects.get(pk=att.pk).first_contact_at, esperado)
