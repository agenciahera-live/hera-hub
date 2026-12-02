"""Estado das aulas da Hera Academy por criador (pedido da Mariana de 01/12/2026).

Concluída (LessonProgress, como sempre), incompleta (LessonStart sem LessonProgress) e não iniciada. Aula do YouTube
toca dentro do app (play = começou; ~90% assistido = concluída; sem o botão "Marquei como assistida"); aula de outro
link: "Assistir a aula" = começou; o botão = concluída. Vídeo que não toca no app avisa a gestão."""
import datetime as dt

from django.db import transaction
from django.db.utils import DatabaseError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from core.access import assign_manager
from core.rls import as_user, set_context, system_context
from crm.models import Creator
from data import engine as E
from engage import academy as A
from engage import lesson_progress as LP
from engage.models import Course, Lesson, LessonProgress, LessonStart, ModuleRelease, Notification

from . import factories as F

YT = "https://youtu.be/abcdefghijk"


class LinkDoYoutubeTests(SimpleTestCase):
    def test_formatos_do_youtube(self):
        for url in ("https://youtu.be/abcdefghijk", "https://youtu.be/abcdefghijk?si=xyz", "https://www.youtube.com/watch?v=abcdefghijk&t=10",
                    "https://m.youtube.com/watch?v=abcdefghijk", "https://www.youtube.com/embed/abcdefghijk",
                    "https://youtube.com/shorts/abcdefghijk", "https://www.youtube-nocookie.com/embed/abcdefghijk",
                    "https://www.youtube.com/live/abcdefghijk?feature=share"):
            self.assertEqual(LP.youtube_id(url), "abcdefghijk", url)

    def test_outros_links_nao_sao_youtube(self):
        for url in ("https://drive.google.com/file/d/123/view", "https://vimeo.com/123", "https://example.com/v",
                    "https://www.youtube.com/@canal", "https://youtu.be/curto", "", None, "https://notyoutube.com/watch?v=abcdefghijk"):
            self.assertIsNone(LP.youtube_id(url), url)


class EstadoDasAulasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.admin = F.user(role="admin", ag=cls.ag)
        cls.conteudo = F.user(role="conteudo", ag=cls.ag)
        cls.gestora = F.user(role="gestora", ag=cls.ag)
        cls.outra = F.user(role="gestora", ag=cls.ag)
        cls.ua, cls.ub = F.user(), F.user()
        cls.a = F.creator(cls.ag, username="aula.a.demo", streamer_user=cls.ua)
        cls.b = F.creator(cls.ag, username="aula.b.demo", streamer_user=cls.ub)
        assign_manager(cls.a, cls.gestora)
        assign_manager(cls.b, cls.outra)
        today = E.tiktok_today()
        F.snapshot(cls.a, E.month_start(today), today, diamonds=3000, hours=4, valid_days=2, streams=3)
        co = Course.objects.create(agency=cls.ag, title="Criação de Conteúdo", order=0, opens_on="acesso")
        cls.yt = Lesson.objects.create(course=co, title="Aula do YouTube", video_url=YT, order=0)
        cls.drive = Lesson.objects.create(course=co, title="Aula do Drive", video_url="https://drive.google.com/file/d/1/view", order=1)
        cls.terceira = Lesson.objects.create(course=co, title="Terceira aula", video_url="https://youtu.be/zyxwvutsrqp", order=2)
        nivel = Course.objects.create(agency=cls.ag, title="Avançado", order=1, opens_on="nivel", opens_level=3)
        cls.fechada = Lesson.objects.create(course=nivel, title="Aula fechada", video_url=YT, order=0)
        set_context()

    def tearDown(self):
        set_context()

    def _evento(self, lesson, event, **extra):
        return self.client.post(reverse("lesson_event", args=[lesson.pk]), {"event": event, **extra})

    def _estado(self, c, lesson):
        with system_context():
            if LessonProgress.objects.filter(creator=c, lesson=lesson).exists():
                return "concluida"
            return "incompleta" if LessonStart.objects.filter(creator=c, lesson=lesson).exists() else "nao_iniciada"

    # ------------------------------------------------------------ tela da aula
    def test_aula_do_youtube_toca_no_app_sem_o_botao_de_marcar(self):
        self.client.force_login(self.ua)
        r = self.client.get(reverse("lesson", args=[self.yt.pk]))
        html = r.content.decode()
        self.assertIn("youtube.com/iframe_api", html)
        self.assertIn('videoId: "abcdefghijk"', html)
        self.assertIn("rel: 0", html)  # no fim, só vídeos do mesmo canal
        self.assertIn("SHARE = 0.9", html)  # sem vírgula do pt-BR dentro do script
        self.assertEqual(r["Referrer-Policy"], "strict-origin-when-cross-origin")
        # caminho reserva (vídeo que não toca): só "Assistir no YouTube", escondido; sem "Marquei como assistida" (4-A, 02/12)
        self.assertIn('id="aula-fallback" style="display:none"', html)
        self.assertNotIn("Marquei como assistida", html)

    def test_aula_de_outro_link_so_abre_o_link(self):
        self.client.force_login(self.ua)
        r = self.client.get(reverse("lesson", args=[self.drive.pk]))
        self.assertNotContains(r, "iframe_api")
        self.assertContains(r, reverse("lesson_watch", args=[self.drive.pk]))
        self.assertNotContains(r, "Marquei como assistida")
        self.assertNotEqual(r.get("Referrer-Policy"), "strict-origin-when-cross-origin")

    def test_cadastro_de_aula_aceita_so_youtube(self):
        from web.admin import LessonForm

        base = {"course": self.drive.course_id, "title": "Aula nova", "minutes": 5, "order": 1, "topic": ""}
        self.assertFalse(LessonForm(data={**base, "video_url": "https://drive.google.com/file/d/xyz/view"}).is_valid())
        self.assertTrue(LessonForm(data={**base, "video_url": "https://youtu.be/abcdefghijk"}).is_valid())
        # aula antiga com outro link continua podendo ser salva sem trocar o link
        self.assertNotIn("video_url", LessonForm(data={**base, "video_url": self.drive.video_url}, instance=self.drive).errors)

    # ------------------------------------------------------------ gravação
    def test_play_e_90_por_cento_no_youtube(self):
        self.client.force_login(self.ua)
        self.assertEqual(self._estado(self.a, self.yt), "nao_iniciada")
        self.assertEqual(self._evento(self.yt, "play").status_code, 204)
        self.assertEqual(self._estado(self.a, self.yt), "incompleta")
        self._evento(self.yt, "play")  # outro play não duplica
        with system_context():
            self.assertEqual(LessonStart.objects.filter(creator=self.a, lesson=self.yt).count(), 1)
        self.assertEqual(self._evento(self.yt, "done").status_code, 204)
        self.assertEqual(self._estado(self.a, self.yt), "concluida")
        self.assertEqual(self._evento(self.yt, "qualquer").status_code, 400)

    def test_outro_link_assistir_fica_incompleta(self):
        self.client.force_login(self.ua)
        r = self.client.get(reverse("lesson_watch", args=[self.drive.pk]))
        self.assertRedirects(r, self.drive.video_url, fetch_redirect_response=False)
        self.assertEqual(self._estado(self.a, self.drive), "incompleta")
        self.client.post(reverse("lesson", args=[self.drive.pk]))  # o antigo "Marquei como assistida" não grava mais
        self.assertEqual(self._estado(self.a, self.drive), "incompleta")

    def test_aula_fechada_nao_grava_nada(self):
        self.client.force_login(self.ua)
        self.assertEqual(self._evento(self.fechada, "play").status_code, 404)
        self.client.get(reverse("lesson_watch", args=[self.fechada.pk]))
        with system_context():
            self.assertFalse(LessonStart.objects.filter(lesson=self.fechada).exists())

    def test_quem_saiu_ou_a_gestao_nao_grava(self):
        self.client.force_login(self.gestora)
        self._evento(self.yt, "play")
        with system_context():
            self.assertEqual(LessonStart.objects.count(), 0)

    # ------------------------------------------------------------ vídeo que não toca no app
    def test_video_que_nao_toca_avisa_a_gestao_uma_vez_e_some_quando_volta(self):
        self.client.force_login(self.ua)
        self.assertEqual(self._evento(self.yt, "erro", code="150").status_code, 204)
        self._evento(self.yt, "erro", code="150")
        with system_context():
            ls = Lesson.objects.get(pk=self.yt.pk)
            self.assertEqual(ls.embed_error_code, 150)
            avisos = Notification.objects.filter(kind="academy_video")
            self.assertEqual(sorted(avisos.values_list("user_id", flat=True)), sorted([self.admin.pk, self.conteudo.pk]))
        self.client.force_login(self.admin)
        r = self.client.get(reverse("g_content"))
        self.assertContains(r, "Aula do YouTube")
        self.assertContains(r, "a incorporação está desligada no YouTube")
        self.client.force_login(self.ua)
        self._evento(self.yt, "play")  # voltou a tocar
        with system_context():
            self.assertIsNone(Lesson.objects.get(pk=self.yt.pk).embed_error_at)

    def test_codigo_de_erro_desconhecido_e_ignorado(self):
        self.client.force_login(self.ua)
        self._evento(self.yt, "erro", code="abc")
        self._evento(self.yt, "erro", code="999")
        with system_context():
            self.assertIsNone(Lesson.objects.get(pk=self.yt.pk).embed_error_at)
            self.assertFalse(Notification.objects.filter(kind="academy_video").exists())

    def test_link_novo_apaga_o_aviso(self):
        with system_context():
            Lesson.objects.filter(pk=self.yt.pk).update(embed_error_at=timezone.now(), embed_error_code=101)
            ls = Lesson.objects.get(pk=self.yt.pk)
            ls.title = "Só o título mudou"
            ls.save()
            self.assertIsNotNone(Lesson.objects.get(pk=self.yt.pk).embed_error_at)
            ls.video_url = "https://youtu.be/novonovonov"
            ls.save()
            self.assertIsNone(Lesson.objects.get(pk=self.yt.pk).embed_error_at)

    # ------------------------------------------------------------ o que já existia continua igual
    def test_concluida_antiga_continua_e_incompleta_nao_conta_como_vista(self):
        with system_context():
            antiga = LessonProgress.objects.create(creator=self.a, lesson=self.drive, completed_at=timezone.now() - dt.timedelta(days=20))
            LessonStart.objects.create(creator=self.a, lesson=self.yt)
            a = Creator.objects.get(pk=self.a.pk)
            s = LP.creator_summary(a, A.modules(a, include_hidden=True))
            self.assertEqual((s.done, s.started, s.todo), (1, 1, 1))
            self.assertEqual(next(when for l, st, when in s.items if l.pk == self.drive.pk), antiga.completed_at)
            # próxima aula (fila, primeiro acesso, sugestão): a incompleta ainda não foi vista
            self.assertEqual(A.next_open_lesson(a).pk, self.yt.pk)

    # ------------------------------------------------------------ gestão
    def test_ficha_mostra_a_linha_e_a_lista(self):
        with system_context():
            LessonProgress.objects.create(creator=self.a, lesson=self.drive)
            LessonStart.objects.create(creator=self.a, lesson=self.yt)
        self.client.force_login(self.gestora)
        r = self.client.get(reverse("g_creator", args=[self.a.pk]))
        self.assertContains(r, "1 concluída · 1 incompleta · 1 não iniciada")
        self.assertContains(r, "incompleta, começou em")
        self.assertContains(r, "Terceira aula · não iniciada")
        self.assertNotContains(r, "Aula fechada")

    def test_lista_de_criadores_tem_a_coluna_e_o_calculo_em_lote_bate(self):
        with system_context():
            LessonProgress.objects.create(creator=self.b, lesson=self.yt)
            ModuleRelease.objects.create(creator=self.b, course=self.fechada.course)
            LessonStart.objects.create(creator=self.b, lesson=self.fechada)
            cs = list(Creator.objects.filter(agency=self.ag).prefetch_related("snapshots", "group_history"))
            lote = LP.summaries(cs, self.ag)
            for c in cs:
                um = LP.creator_summary(c, A.modules(c, include_hidden=True))
                self.assertEqual((lote[c.pk].done, lote[c.pk].started, lote[c.pk].todo), (um.done, um.started, um.todo), c.username)
            self.assertEqual((lote[self.b.pk].done, lote[self.b.pk].started, lote[self.b.pk].todo), (1, 1, 2))
        self.client.force_login(self.admin)
        r = self.client.get(reverse("g_creators"))
        self.assertContains(r, "<th>Academy</th>", html=False)
        self.assertContains(r, "1 concluída · 1 incompleta · 2 não iniciadas")
        csv = self.client.get(reverse("g_creators") + "?export=csv").content.decode()
        self.assertIn("Aulas concluídas", csv)

    # ------------------------------------------------------------ isolamento no banco
    def test_cada_criador_so_le_e_grava_o_que_e_dele(self):
        with system_context():
            LessonStart.objects.create(creator=self.b, lesson=self.yt)
        with as_user(self.ua):
            self.assertEqual(LessonStart.objects.count(), 0)
            with self.assertRaises(DatabaseError), transaction.atomic():
                LessonStart.objects.create(creator=self.b, lesson=self.drive)
        with as_user(self.gestora):
            self.assertEqual(LessonStart.objects.count(), 0)  # o b é da outra carteira
            with self.assertRaises(DatabaseError), transaction.atomic():
                LessonStart.objects.create(creator=self.a, lesson=self.drive)  # só o próprio criador grava
        with as_user(self.outra):
            self.assertEqual(LessonStart.objects.count(), 1)
