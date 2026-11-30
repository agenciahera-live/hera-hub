"""Cursos extras (passo 5.4; decisão 3A da Mariana de 23/11/2026): liberar para vários de uma vez por nível, grupo,
trilha e nicho; seção "Cursos extras" na Hera Academy; lotes com histórico e "Desfazer". Dados inventados (.demo)."""
import datetime as dt

from django.test import TestCase
from django.urls import reverse

from core.access import assign_manager
from core.rls import as_user, set_context, system_context
from crm.models import Note
from data import engine as E
from data.models import CreatorGroupHistory, MonthlyResult
from engage import extra_courses as X
from engage.models import Course, ExtraReleaseBatch, Lesson, LessonProgress, ModuleRelease, Notification

from . import factories as F


class CursosExtrasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.curso = Course.objects.create(agency=cls.ag, title="Organização financeira", opens_on="gestao", order=90)
        cls.aula = Lesson.objects.create(course=cls.curso, title="Separar o dinheiro da LIVE", minutes=8)
        cls.ua, cls.ub, cls.uc = F.user(), F.user(), F.user()
        cls.a = F.creator(cls.ag, username="gamer.demo", streamer_user=cls.ua, niche="gamer", track="primeira_live")
        cls.b = F.creator(cls.ag, username="musica.demo", streamer_user=cls.ub, niche="musica")
        cls.c = F.creator(cls.ag, username="outra.carteira.demo", streamer_user=cls.uc, niche="gamer")
        cls.g, cls.g2 = F.user(role="gestora", ag=cls.ag), F.user(role="gestora", ag=cls.ag)
        cls.admin = F.user(role="admin", ag=cls.ag)
        cls.fin = F.user(role="financeiro", ag=cls.ag)
        assign_manager(cls.a, cls.g)
        assign_manager(cls.b, cls.g)
        assign_manager(cls.c, cls.g2)
        pm = E.prev_month(E.tiktok_today())
        for cr, tier in ((cls.a, 3), (cls.b, 1), (cls.c, 5)):
            MonthlyResult.objects.create(creator=cr, month=pm, diamonds=1000, source="backstage", tier=tier)
        CreatorGroupHistory.objects.create(creator=cls.c, group_name="Diamante", since=dt.date(2026, 10, 1))
        CreatorGroupHistory.objects.create(creator=cls.a, group_name="Prata", since=dt.date(2026, 10, 1))
        set_context()

    def tearDown(self):
        set_context()

    def _url(self, **q):
        return reverse("g_extra_courses") + "?" + "&".join(f"{k}={v}" for k, v in q.items())

    def test_gestora_libera_pela_carteira_com_filtro_de_nicho(self):
        self.client.force_login(self.g)
        tela = self.client.get(self._url(course=self.curso.pk, niche="gamer"))
        self.assertContains(tela, "@gamer.demo")
        self.assertNotContains(tela, "@outra.carteira.demo")  # outra carteira não entra
        self.assertContains(tela, "Liberar para 1 criador")
        r = self.client.post(reverse("g_extra_courses"), {"a": "release", "course": self.curso.pk, "niche": "gamer"}, follow=True)
        self.assertContains(r, "liberado para 1 criador")
        with system_context():
            self.assertEqual(list(ModuleRelease.objects.filter(course=self.curso).values_list("creator__username", flat=True)), ["gamer.demo"])
            batch = ExtraReleaseBatch.objects.get()
            self.assertEqual((batch.count, batch.description), (1, "nicho Gamer"))
            self.assertTrue(Notification.objects.filter(user=self.ua, title="Um curso extra abriu para você na Hera Academy").exists())
            self.assertTrue(Note.objects.filter(creator=self.a, body__contains="curso extra “Organização financeira” liberado").exists())
        # no app: seção "Cursos extras" só para quem recebeu
        self.client.force_login(self.ua)
        app = self.client.get(reverse("academy"))
        self.assertContains(app, "Cursos extras")
        self.assertContains(app, "Organização financeira")
        self.assertEqual(self.client.get(reverse("lesson", args=[self.aula.pk])).status_code, 200)
        self.client.force_login(self.ub)
        self.assertNotContains(self.client.get(reverse("academy")), "Organização financeira")
        self.assertEqual(self.client.get(reverse("lesson", args=[self.aula.pk])).status_code, 404)

    def test_socia_libera_por_nivel_e_grupo_e_desfaz(self):
        with system_context():
            ModuleRelease.objects.create(creator=self.a, course=self.curso)  # já tinha (liberado na ficha)
            LessonProgress.objects.create(creator=self.c, lesson=self.aula)
        self.client.force_login(self.admin)
        tela = self.client.get(self._url(course=self.curso.pk, level_min=3))
        self.assertContains(tela, "Liberar para 1 criador")  # @outra.carteira.demo (Nível 5); @gamer.demo já tinha
        self.assertContains(tela, "1 já tinha o curso liberado")
        self.client.post(reverse("g_extra_courses"), {"a": "release", "course": self.curso.pk, "level_min": "3"})
        with system_context():
            batch = ExtraReleaseBatch.objects.get()
            self.assertEqual(list(batch.releases.values_list("creator_id", flat=True)), [self.c.pk])
        # a gestora não desfaz o lote da sócia
        self.client.force_login(self.g)
        self.assertEqual(self.client.post(reverse("g_extra_courses"), {"a": "undo", "batch": batch.pk}).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(reverse("g_extra_courses"), {"a": "undo", "batch": batch.pk})
        with system_context():
            self.assertFalse(ModuleRelease.objects.filter(creator=self.c).exists())
            self.assertTrue(ModuleRelease.objects.filter(creator=self.a).exists())  # a liberação da ficha fica
            self.assertTrue(LessonProgress.objects.filter(creator=self.c).exists())  # a aula assistida fica
            self.assertIsNotNone(ExtraReleaseBatch.objects.get().undone_at)
        with system_context():
            got = [c.username for c in X.matching(Creator_all(self.ag), {"groups": ["Prata", "Diamante"]})]
        self.assertEqual(got, ["gamer.demo", "outra.carteira.demo"])

    def test_quem_acessa_e_o_banco(self):
        self.client.force_login(self.fin)
        self.assertEqual(self.client.get(reverse("g_extra_courses")).status_code, 403)
        with system_context():
            ExtraReleaseBatch.objects.create(agency=self.ag, course=self.curso, count=0, created_by=self.admin)
        with as_user(self.g2):
            self.assertEqual(ExtraReleaseBatch.objects.count(), 1)
            self.assertEqual(ExtraReleaseBatch.objects.update(count=9), 0)  # não desfaz lote de outra pessoa
            # e não libera para quem não é da carteira dela (o banco barra)
            from django.db import DatabaseError, transaction

            with self.assertRaises(DatabaseError), transaction.atomic():
                ModuleRelease.objects.create(creator=self.a, course=self.curso)
        with as_user(self.ua):
            self.assertEqual(ExtraReleaseBatch.objects.count(), 0)

    def test_filtros_viram_texto(self):
        self.assertEqual(X.describe({"level_min": 3, "level_max": 3}), "Nível 3")
        self.assertEqual(X.describe({"level_min": 5, "groups": ["Diamante"], "tracks": ["outra_agencia"]}),
                         "Nível 5 ou mais · grupo Diamante · trilha Veio de outra agência")
        self.assertEqual(X.describe({}), "todos")


def Creator_all(ag):
    from crm.models import Creator

    return Creator.objects.filter(agency=ag)
