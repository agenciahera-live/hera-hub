"""“Sobre mim” no Perfil e lembretes no Perfil (avaliação da Mariana de 02/12/2026, itens 11 e 3).

11: perguntas configuráveis em Configurações; tudo opcional; só o criador grava; leem ele, a gestora dele (ou a
    gestora parceira) e as sócias; apagado na anonimização.
3:  os lembretes saem do Meu plano e vão para o Perfil; o lembrete novo "Campanha nova para mim" começa ligado.
"""
import datetime as dt

from django.db import DatabaseError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.access import assign_manager
from core.rls import as_user, set_context, system_context
from crm import about as A
from crm.models import AboutAnswer, AboutQuestion
from engage import plan as P
from engage.models import Campaign, CreatorPlan, Notification
from engage.tom import verificar_tom

from . import factories as F


class SobreMimTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.u1, cls.u2 = F.user(), F.user()
        cls.c1 = F.creator(cls.ag, username="um.demo", streamer_user=cls.u1)
        cls.c2 = F.creator(cls.ag, username="dois.demo", streamer_user=cls.u2)
        cls.gx, cls.gy = F.user(role="gestora", ag=cls.ag), F.user(role="gestora", ag=cls.ag)
        cls.admin = F.user(role="admin", ag=cls.ag)
        cls.rec = F.user(role="recrutadora", ag=cls.ag)
        cls.analista = F.user(role="analista", ag=cls.ag)
        assign_manager(cls.c1, cls.gx)
        assign_manager(cls.c2, cls.gy)
        type(cls.c1).objects.filter(pk=cls.c1.pk).update(recruited_by=cls.rec)
        cls.qs = list(AboutQuestion.objects.filter(agency=cls.ag))
        set_context()

    def tearDown(self):
        set_context()

    def test_perguntas_padrao_criadas_e_sem_palavra_vetada(self):
        self.assertEqual([q.text for q in self.qs], [t for t, _ in A.DEFAULT_QUESTIONS])
        for q in self.qs:
            self.assertEqual(verificar_tom(f"{q.text} {q.help}"), [], q.text)
        with system_context():
            self.assertEqual(A.ensure_questions(self.ag), 0)  # não duplica nem mexe nas que existem

    def test_criador_responde_em_atalhos_e_apaga_deixando_em_branco(self):
        q1, q2 = self.qs[1], self.qs[6]
        self.client.force_login(self.u1)
        perfil = self.client.get(reverse("profile"))
        self.assertContains(perfil, reverse("about_me"))  # Perfil › Atalhos (02/12/2026, 3-B)
        self.assertNotContains(perfil, q1.text)  # o formulário não fica mais no Perfil
        r = self.client.get(reverse("about_me"))
        self.assertContains(r, q1.text)
        self.assertNotContains(r, "Pular por agora")
        self.client.post(reverse("about_me"), {f"q{q1.pk}": "A Mel, vira-lata", f"q{q2.pk}": "  Gosto de conversar  "})
        with system_context():
            self.assertEqual(dict(AboutAnswer.objects.filter(creator=self.c1).values_list("question_id", "text")),
                             {q1.pk: "A Mel, vira-lata", q2.pk: "Gosto de conversar"})
        self.assertContains(self.client.get(reverse("about_me")), "A Mel, vira-lata")
        self.client.post(reverse("about_me"), {f"q{q1.pk}": "", f"q{q2.pk}": "Gosto de conversar"})
        with system_context():
            self.assertEqual(list(AboutAnswer.objects.filter(creator=self.c1).values_list("question_id", flat=True)), [q2.pk])

    def test_primeiro_acesso_salva_ou_pula_e_segue_para_o_passo_3(self):
        self.client.force_login(self.u2)
        r = self.client.get(reverse("about_me") + "?inicio=1")
        self.assertContains(r, "Pular por agora")
        r = self.client.post(reverse("about_me"), {"inicio": "1", f"q{self.qs[0].pk}": "Du"})
        self.assertRedirects(r, "/boas-vindas/?s=3", fetch_redirect_response=False)

    def test_cartao_da_tela_inicial_ate_responder_ou_fechar(self):
        self.client.force_login(self.u1)
        self.assertContains(self.client.get("/"), "Conte um pouco sobre você")
        self.client.post(reverse("about_me"), {f"q{self.qs[0].pk}": "Lu"})
        self.assertNotContains(self.client.get("/"), "Conte um pouco sobre você")  # respondeu
        self.client.force_login(self.u2)
        self.assertContains(self.client.get("/"), "Conte um pouco sobre você")
        r = self.client.post(reverse("about_me"), {"a": "close_card"})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        self.assertNotContains(self.client.get("/"), "Conte um pouco sobre você")  # fechou
        with system_context():
            self.assertFalse(AboutAnswer.objects.filter(creator=self.c2).exists())

    def test_pergunta_desativada_some_da_tela_e_a_resposta_fica_na_ficha(self):
        q = self.qs[4]
        with system_context():
            AboutAnswer.objects.create(creator=self.c1, question=q, text="Lilás")
            AboutQuestion.objects.filter(pk=q.pk).update(active=False)
        self.client.force_login(self.u1)
        self.assertNotContains(self.client.get(reverse("about_me")), q.text)
        self.client.force_login(self.gx)
        r = self.client.get(reverse("g_creator", args=[self.c1.pk]))
        self.assertContains(r, "Sobre mim")
        self.assertContains(r, "Lilás")

    def test_banco_so_o_criador_grava_e_leem_ele_a_gestora_dele_e_as_socias(self):
        with as_user(self.u1):
            AboutAnswer.objects.create(creator_id=self.c1.pk, question=self.qs[0], text="Lu")
            self.assertEqual(AboutAnswer.objects.count(), 1)
        for quem in (self.gx, self.admin):
            with as_user(quem):
                self.assertEqual(AboutAnswer.objects.count(), 1, quem)
        for quem in (self.u2, self.gy, self.rec, self.analista):
            with as_user(quem):
                self.assertEqual(AboutAnswer.objects.count(), 0, quem)
        for quem in (self.gx, self.admin, self.u2):  # ninguém grava pelo criador
            with as_user(quem):
                with self.assertRaises(DatabaseError):
                    with transaction.atomic():
                        AboutAnswer.objects.create(creator_id=self.c1.pk, question=self.qs[1], text="x")

    def test_ficha_mostra_o_sobre_mim_so_para_quem_edita(self):
        with system_context():
            AboutAnswer.objects.create(creator=self.c1, question=self.qs[1], text="Dois gatos")
        self.client.force_login(self.gx)
        self.assertContains(self.client.get(reverse("g_creator", args=[self.c1.pk])), "Dois gatos")
        self.client.force_login(self.analista)
        r = self.client.get(reverse("g_creator", args=[self.c1.pk]))
        self.assertNotContains(r, 'id="sobre-mim"')

    def test_configuracoes_barram_pergunta_com_palavra_vetada(self):
        from web.admin import AboutQuestionForm

        self.assertFalse(AboutQuestionForm(data={"text": "Qual a sua meta do mês?", "help": "", "order": 9, "active": "on"}).is_valid())
        self.assertTrue(AboutQuestionForm(data={"text": "Qual a sua música favorita?", "help": "", "order": 9, "active": "on"}).is_valid())

    def test_anonimizacao_apaga_as_respostas(self):
        with system_context():
            AboutAnswer.objects.create(creator=self.c1, question=self.qs[0], text="Lu")
            A.forget(self.c1)
            self.assertFalse(AboutAnswer.objects.filter(creator=self.c1).exists())


class LembretesNoPerfilTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.u1 = F.user()
        cls.c1 = F.creator(cls.ag, username="um.demo", streamer_user=cls.u1)
        cls.today = timezone.localdate()
        set_context()

    def tearDown(self):
        set_context()

    def _titulos(self):
        with system_context():
            return list(Notification.objects.filter(user=self.u1, kind=P.NOTIFY_KIND).values_list("title", flat=True))

    def test_lembretes_no_perfil_e_campanha_nova_comeca_ligado(self):
        self.client.force_login(self.u1)
        r = self.client.get(reverse("profile"))
        self.assertContains(r, 'id="lembretes"')
        self.assertContains(r, 'value="remind_new_campaign" checked')
        self.assertNotContains(r, 'value="remind_live_day" checked')
        self.assertNotContains(self.client.get(reverse("my_plan")), 'name="on"')  # saíram do Meu plano
        self.client.post(reverse("profile"), {"a": "reminders", "on": ["remind_battle"]})
        with system_context():
            p = CreatorPlan.objects.get(creator=self.c1)
        self.assertTrue(p.remind_battle)
        self.assertFalse(p.remind_new_campaign)

    def test_campanha_nova_avisa_depois_da_primeira_rodada_mesmo_sem_plano(self):
        with system_context():
            self.assertFalse(CreatorPlan.objects.filter(creator=self.c1).exists())
            Campaign.objects.create(agency=self.ag, name="Antiga Demo", source="interna", start=self.today,
                                    end=self.today + dt.timedelta(days=5))
            P.daily_reminders(self.ag, self.today)  # primeira vez: só guarda as que já aparecem
        self.assertEqual(self._titulos(), [])
        with system_context():
            nova = Campaign.objects.create(agency=self.ag, name="Nova Demo", source="interna", start=self.today,
                                           end=self.today + dt.timedelta(days=5))
            P.daily_reminders(self.ag, self.today)
            P.daily_reminders(self.ag, self.today)  # rodou duas vezes: não repete
        self.assertEqual(self._titulos(), ["Campanha nova da Hera para você: Nova Demo 🏆"])  # a interna é da Hera
        for t in self._titulos():
            self.assertEqual(verificar_tom(t), [])
        with system_context():
            n = Notification.objects.get(user=self.u1, kind=P.NOTIFY_KIND)
            self.assertEqual(n.url, f"/campanhas/{nova.pk}/")

    def test_campanha_nova_desligada_nao_avisa(self):
        with system_context():
            P.daily_reminders(self.ag, self.today)
            CreatorPlan.objects.filter(creator=self.c1).update(remind_new_campaign=False)
            Campaign.objects.create(agency=self.ag, name="Nova Demo", source="interna", start=self.today,
                                    end=self.today + dt.timedelta(days=5))
            P.daily_reminders(self.ag, self.today)
        self.assertEqual(self._titulos(), [])
