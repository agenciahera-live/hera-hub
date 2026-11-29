"""Conquistas: aviso no sininho e parabéns no rodízio da fila (passo 5.3, etapa f; plano da Mariana de 26/11/2026).

Números inventados (regra 11 do CLAUDE.md)."""
import datetime as dt

from django.test import TestCase
from django.utils import timezone

from core.access import assign_manager
from core.models import AgencySettings
from core.rls import set_context, system_context
from crm.models import Contact
from engage import achievement_admin as AA
from engage import achievements as A
from engage.models import Achievement, MessageTemplate, Notification
from engage.playbook import MESSAGES
from engage.tom import verificar_tom_mensagem
from web import services as S

from . import factories as F

LAUNCH = dt.date(2026, 11, 1)


class AvisosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.ua = F.user()
        cls.c = F.creator(cls.ag, username="avisos.demo", streamer_user=cls.ua)
        cls.g = F.user(role="gestora", ag=cls.ag)
        assign_manager(cls.c, cls.g)
        AgencySettings.objects.filter(agency=cls.ag).update(achievements_launch=LAUNCH)
        set_context()

    def setUp(self):
        set_context(system=True)

    def tearDown(self):
        set_context()

    def _add(self, code, track, on, before=False, **kw):
        return Achievement.objects.create(creator=self.c, code=code, track=track, achieved_on=None if before else on,
                                          before_app=before, **kw)

    def _notes(self):
        return list(Notification.objects.filter(user=self.ua, kind="conquista").values_list("title", "body"))

    def test_sininho_so_para_as_conquistas_a_partir_da_estreia_e_uma_vez(self):
        self._add("nivel-1", "niveis", None, before=True)            # antes do app: sem aviso
        self._add("tempo-1-ano", "casa", dt.date(2026, 10, 20))     # antes da estreia: sem aviso
        self.assertEqual(AA.notify_new(self.ag), 0)
        self.assertEqual(self._notes(), [])
        self._add("nivel-2", "niveis", dt.date(2026, 11, 30))
        self.assertEqual(AA.notify_new(self.ag), 1)
        self.assertEqual(self._notes(), [("Conquista nova: Nível 2 🏅", "Já está na sua coleção, em Conquistas e prêmios.")])
        self.assertEqual(AA.notify_new(self.ag), 0)  # não repete
        # várias no mesmo dia: um aviso só
        self._add("nivel-3", "niveis", dt.date(2026, 12, 31))
        self._add("tempo-2-anos", "casa", dt.date(2026, 12, 20))
        self.assertEqual(AA.notify_new(self.ag), 1)
        title, body = self._notes()[0]
        self.assertEqual(title, "2 conquistas novas 🏅")
        self.assertIn("“2 anos de Hera” e “Nível 3”", body)

    def test_sem_estreia_nao_avisa(self):
        AgencySettings.objects.filter(agency=self.ag).update(achievements_launch=None)
        self._add("nivel-2", "niveis", dt.date(2026, 11, 30))
        self.assertEqual(AA.notify_new(self.ag), 0)
        AgencySettings.objects.filter(agency=self.ag).update(achievements_launch=LAUNCH)

    def test_recorde_novo_avisa_de_novo(self):
        a = self._add("recorde-pessoal", "mes", dt.date(2026, 11, 30), value=300_000, num="300K")
        AA.notify_new(self.ag)
        f = A.Fact("recorde-pessoal", "mes", dt.date(2026, 12, 31), month=dt.date(2026, 12, 1), value=400_000, num="400K", repeat=True)
        A.apply(self.c, {f.code: f})
        a.refresh_from_db()
        self.assertIsNone(a.notified_at)
        self.assertEqual(AA.notify_new(self.ag), 1)
        self.assertEqual(len(self._notes()), 2)

    def test_parabens_entra_no_rodizio_ate_o_enviei(self):
        today = timezone.localdate()
        self._add("tempo-1-ano", "casa", None, before=True)  # antes do app: não entra
        self.assertEqual(AA.fresh_for_message(self.c), "")
        self._add("nivel-5", "niveis", today - dt.timedelta(days=2))
        self.assertEqual(S._pick_rotation(self.c, "CONQ-NOVA"), ("CONQ-NOVA", {"conquista": "a conquista “Nível 5”"}))
        Contact.objects.create(creator=self.c, user=self.g, template_code="CONQ-NOVA", body="x")
        self.assertEqual(AA.fresh_for_message(self.c), "")
        self.assertNotEqual(S._pick_rotation(self.c, "")[0], "CONQ-NOVA")
        # conquista com mais de 30 dias não entra mais
        Achievement.objects.filter(creator=self.c).update(updated_at=timezone.now())
        Contact.objects.filter(creator=self.c).delete()
        Achievement.objects.filter(creator=self.c, code="nivel-5").update(achieved_on=today - dt.timedelta(days=AA.FRESH_DAYS + 1))
        self.assertEqual(AA.fresh_for_message(self.c), "")

    def test_mensagem_provisoria_passa_no_tom(self):
        body = next(m["body"] for m in MESSAGES if m["code"] == "CONQ-NOVA")
        self.assertEqual(verificar_tom_mensagem(body), [])
        self.assertTrue(MessageTemplate.objects.filter(agency=self.ag, code="CONQ-NOVA").exists())
