"""1:1 marcado pelo próprio criador no app (avaliação da Mariana de 02/12/2026, item 9).

Decisões: todos os criadores; um por mês; pelo Meet, com o link enviado no grupo individual; 30 minutos; marcar com
3 dias de antecedência; remarcar ou cancelar até 3 horas antes; lembrete um dia antes; o criador marca em Perfil ›
Atalhos e a tela inicial mostra só a conversa marcada.
"""
import datetime as dt

from django.db import DatabaseError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.access import assign_manager
from core.rls import as_user, set_context, system_context
from crm import meetings as MT
from crm.models import Contact, MeetingBooking, MeetingDayOff, MeetingSlot
from engage.models import MessageTemplate, Notification
from engage.tom import verificar_tom_mensagem

from . import factories as F
from .test_tom import _texto_da_pagina


def _at(d, h, m=0):
    return timezone.make_aware(dt.datetime.combine(d, dt.time(h, m)))


SEG = dt.date(2026, 12, 7)  # segunda-feira
AGORA = _at(SEG, 10)
QUI = dt.date(2026, 12, 10)  # primeiro dia possível (3 dias depois)


class RegrasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.u1, cls.u2, cls.u3 = F.user(), F.user(), F.user()
        cls.c1 = F.creator(cls.ag, username="um.demo", streamer_user=cls.u1)
        cls.c2 = F.creator(cls.ag, username="dois.demo", streamer_user=cls.u2)
        cls.c3 = F.creator(cls.ag, username="sem.gestora.demo", streamer_user=cls.u3)
        cls.gx = F.user(role="gestora", ag=cls.ag, first_name="Gabi")
        assign_manager(cls.c1, cls.gx)
        assign_manager(cls.c2, cls.gx)
        MeetingSlot.objects.create(agency=cls.ag, manager=cls.gx, weekday=3, start=dt.time(14), end=dt.time(15, 30))  # quinta
        set_context()

    def tearDown(self):
        set_context()

    def _livres(self, user, creator, now=AGORA, **kw):
        with as_user(user):
            return [t for d in MT.free_slots(creator, now, **kw) for t in d["times"]]

    def test_espacos_com_3_dias_de_antecedencia_e_30_minutos(self):
        livres = self._livres(self.u1, self.c1)
        self.assertEqual(livres[:3], [_at(QUI, 14), _at(QUI, 14, 30), _at(QUI, 15)])
        self.assertEqual(livres[3], _at(QUI + dt.timedelta(days=7), 14))
        self.assertEqual(self._livres(self.u1, self.c1, now=_at(dt.date(2026, 12, 8), 10))[0],
                         _at(QUI + dt.timedelta(days=7), 14))  # na terça, a quinta da mesma semana já não dá
        with system_context():
            MeetingDayOff.objects.create(agency=self.ag, manager=self.gx, day=QUI)
        self.assertNotIn(_at(QUI, 14), self._livres(self.u1, self.c1))
        self.assertEqual(self._livres(self.u3, self.c3), [])  # sem gestora: nada para marcar

    def test_marcar_ocupa_o_espaco_sem_mostrar_quem_marcou(self):
        with as_user(self.u1):
            b = MT.book(self.c1, _at(QUI, 14), self.u1, now=AGORA)
        self.assertEqual((b.status, b.manager_id, b.minutes), ("marcado", self.gx.pk, 30))
        self.assertNotIn(_at(QUI, 14), self._livres(self.u2, self.c2))
        with as_user(self.u2):
            self.assertEqual(MeetingBooking.objects.count(), 0)  # o outro criador não lê a conversa de ninguém
            self.assertEqual(MeetingSlot.objects.count(), 0)  # nem a disponibilidade direto
            with self.assertRaises(MT.MeetingError):
                MT.book(self.c2, _at(QUI, 14), self.u2, now=AGORA)
        with system_context():
            n = Notification.objects.get(user=self.gx)
        self.assertIn("@um.demo marcou 1:1 pelo app", n.title)

    def test_um_por_mes_cancelar_e_remarcar_ate_3_horas_antes(self):
        with as_user(self.u1):
            b = MT.book(self.c1, _at(QUI, 14), self.u1, now=AGORA)
            with self.assertRaises(MT.MeetingError):  # já tem uma marcada
                MT.book(self.c1, _at(QUI, 15), self.u1, now=AGORA)
            novo = MT.book(self.c1, _at(QUI, 15), self.u1, reschedule=b, now=AGORA)  # remarcar
            b.refresh_from_db()
            self.assertEqual((b.status, novo.status), ("remarcado", "marcado"))
            self.assertIn(_at(QUI, 14), self._livres(self.u1, self.c1, exclude=novo))
            perto = novo.starts_at - dt.timedelta(hours=2)
            self.assertFalse(MT.can_change(novo, perto))
            with self.assertRaises(MT.MeetingError):
                MT.cancel(novo, self.u1, now=perto)
            MT.cancel(novo, self.u1, now=AGORA)
            self.assertEqual(MeetingBooking.objects.get(pk=novo.pk).status, "cancelado")
        # um por mês: com a conversa de dezembro feita, dezembro fecha e janeiro abre
        with system_context():
            MeetingBooking.objects.create(agency=self.ag, creator=self.c1, manager=self.gx, starts_at=_at(QUI, 14))
        depois = _at(dt.date(2026, 12, 25), 10)  # janela de 28/12 a 10/01: a quinta 31/12 fica de fora, a 07/01 entra
        livres = self._livres(self.u1, self.c1, now=depois)
        self.assertTrue(livres)
        self.assertTrue(all(t.month == 1 for t in livres))

    def test_banco_criador_nao_marca_pelo_outro(self):
        with as_user(self.u1):
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    MeetingBooking.objects.create(agency=self.ag, creator_id=self.c2.pk, manager=self.gx, starts_at=_at(QUI, 15))

    def test_fila_link_do_meet_ate_o_enviei_e_vespera(self):
        from web import services as S

        with system_context():
            b = MeetingBooking.objects.create(agency=self.ag, creator=self.c1, manager=self.gx, starts_at=_at(QUI, 15))
            # marcado na segunda simulada (o "Enviei" só vale depois da marcação; sem isto o teste dependia da data real)
            MeetingBooking.objects.filter(pk=b.pk).update(created_at=AGORA)
            hoje = QUI - dt.timedelta(days=1)  # quarta: véspera
            fila = S.action_queue(type(self.c1).objects.filter(pk=self.c1.pk), self.ag, today=hoje, now=_at(hoje, 9), raw=True)
            codes = {i.code for i in fila}
            self.assertIn("1a1_marcado", codes)
            self.assertIn("1a1_amanha", codes)
            item = next(i for i in fila if i.code == "1a1_marcado")
            S.fill_queue_messages([item], self.ag)
            self.assertIn("qui, 10/12, às 15:00", item.text)
            self.assertIn("[link do Meet]", item.text)
            Contact.objects.create(creator=self.c1, user=self.gx, template_code="1A1-MARCADO", sent_at=_at(hoje, 9, 30))
            fila = S.action_queue(type(self.c1).objects.filter(pk=self.c1.pk), self.ag, today=hoje, now=_at(hoje, 10), raw=True)
            self.assertNotIn("1a1_marcado", {i.code for i in fila})
            self.assertIn("1a1_amanha", {i.code for i in fila})
            # lembrete do criador na véspera, uma vez só
            self.assertEqual(MT.daily_reminders(self.ag, hoje), 1)
            self.assertEqual(MT.daily_reminders(self.ag, hoje), 0)
            self.assertTrue(Notification.objects.filter(user=self.u1, title__startswith="Amanhã tem conversa com a Hera").exists())
            self.assertIsNotNone(MeetingBooking.objects.get(pk=b.pk).reminded_at)

    def test_mensagem_provisoria_sem_palavra_vetada(self):
        with system_context():
            t = MessageTemplate.objects.get(agency=self.ag, code="1A1-MARCADO")
        self.assertEqual(t.source, "provisorio")
        self.assertEqual(verificar_tom_mensagem(t.body), [])


class TelasTests(TestCase):
    """As telas usam a hora de verdade: a gestora atende todos os dias, das 9:00 às 10:00."""

    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.u1, cls.u2 = F.user(), F.user()
        cls.c1 = F.creator(cls.ag, username="um.demo", streamer_user=cls.u1)
        cls.c2 = F.creator(cls.ag, username="dois.demo", streamer_user=cls.u2)
        cls.gx, cls.gy = F.user(role="gestora", ag=cls.ag), F.user(role="gestora", ag=cls.ag)
        assign_manager(cls.c1, cls.gx)
        assign_manager(cls.c2, cls.gy)
        for wd in range(7):
            MeetingSlot.objects.create(agency=cls.ag, manager=cls.gx, weekday=wd, start=dt.time(9), end=dt.time(10))
        set_context()

    def tearDown(self):
        set_context()

    def test_criador_marca_ve_o_cartao_e_salva_na_agenda(self):
        self.client.force_login(self.u1)
        self.assertContains(self.client.get(reverse("profile")), reverse("meeting"))  # Perfil › Atalhos
        r = self.client.get(reverse("meeting"))
        self.assertContains(r, "Escolha o dia e a hora")
        self.assertEqual(verificar_tom_mensagem(_texto_da_pagina(r)), [])
        self.assertNotIn("horário", _texto_da_pagina(r).lower())
        with as_user(self.u1):
            when = MT.free_slots(self.c1)[0]["times"][0]
        self.client.post(reverse("meeting"), {"a": "book", "when": when.isoformat()})
        with system_context():
            b = MeetingBooking.objects.get(creator=self.c1)
        self.assertContains(self.client.get("/"), "Sua conversa com a Hera")
        r = self.client.get(reverse("meeting"))
        self.assertContains(r, "Conversa marcada")
        self.assertContains(r, "Salvar na minha agenda")
        ics = self.client.get(reverse("meeting_ics", args=[b.pk]))
        self.assertEqual(ics["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn("TRIGGER:-P1D", ics.content.decode())
        self.client.force_login(self.u2)
        self.assertEqual(self.client.get(reverse("meeting_ics", args=[b.pk])).status_code, 404)

    def test_criador_sem_disponibilidade_da_gestora(self):
        self.client.force_login(self.u2)  # a gestora dele não cadastrou faixas
        self.assertContains(self.client.get(reverse("meeting")), "Nenhum dia livre nas próximas semanas")

    def test_gestao_cadastra_faixa_e_cancela(self):
        self.client.force_login(self.gy)
        self.client.post(reverse("g_1a1_agenda"), {"a": "slot_add", "weekday": "2", "start": "14:00", "end": "16:00"})
        with system_context():
            self.assertTrue(MeetingSlot.objects.filter(manager=self.gy, weekday=2).exists())
            b = MeetingBooking.objects.create(agency=self.ag, creator=self.c1, manager=self.gx,
                                              starts_at=timezone.now() + dt.timedelta(days=5))
        r = self.client.get(reverse("g_1a1_agenda"))
        self.assertContains(r, "Minha disponibilidade para 1:1")
        self.assertNotContains(r, "@um.demo")  # outra carteira
        self.assertEqual(self.client.post(reverse("g_1a1_agenda"), {"a": "booking_cancel", "booking": b.pk}).status_code, 404)
        self.client.force_login(self.gx)
        self.assertContains(self.client.get(reverse("g_1a1_agenda")), "@um.demo")
        self.client.post(reverse("g_1a1_agenda"), {"a": "booking_cancel", "booking": b.pk})
        with system_context():
            self.assertEqual(MeetingBooking.objects.get(pk=b.pk).status, "cancelado")
            self.assertTrue(Notification.objects.filter(user=self.u1, title__contains="foi cancelada").exists())
