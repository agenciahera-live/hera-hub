"""Ficha do criador, etapa 3 (pedido da Mariana de 01/12/2026): colunas equilibradas.

Linha do tempo com um campo único de registro (nota, o criador escreveu, visita, parou de fazer LIVE, restrição ou
banimento) e "Lembrar em…"; filtros por tipo; lembretes abertos no topo. Lembretes, Restrição, Visitas, Parou de fazer
LIVE, Tags, Acesso ao app e Carteira saem da coluna da direita: caso aberto vira chip com "Encerrar caso", e Carteira,
Acesso ao app (com o grupo do WhatsApp) e Tags abrem em janela. Regras, fila e dados continuam iguais."""
import datetime as dt

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.access import assign_manager
from core.rls import set_context, system_context
from crm.models import AccountCase, CreatorTag, Note, Reminder, StopReason, Visit
from crm.timeline import timeline

from . import factories as F


class ColunasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.g = F.user(role="gestora", ag=cls.ag, first_name="Gabi")
        cls.c = F.creator(cls.ag, username="colunas.demo")
        assign_manager(cls.c, cls.g)
        set_context()

    def setUp(self):
        self.client.force_login(self.g)

    def tearDown(self):
        set_context()

    def _ficha(self):
        return self.client.get(reverse("g_creator", args=[self.c.pk])).content.decode()

    def _registrar(self, **data):
        return self.client.post(reverse("g_creator_action", args=[self.c.pk]), data)

    # ------------------------------------------------------------ o que saiu da coluna da direita
    def test_quadros_sairam_e_viraram_janelas_no_cabecalho(self):
        html = self._ficha()
        for h2 in ("<h2>Lembretes</h2>", "<h2>Restrição ou banimento</h2>", "<h2>Visitas às LIVEs</h2>",
                   "<h2>Parou de fazer LIVE?</h2>", "<h2>Tags internas</h2>", '<section class="card"><h2>Carteira</h2>'):
            self.assertNotIn(h2, html)
        for dlg in ("dlg-carteira", "dlg-acesso", "dlg-tags"):
            self.assertIn(f"heraOpen('{dlg}')", html)
            self.assertIn(f'id="{dlg}"', html)
        # o link do grupo do WhatsApp fica dentro da janela "Acesso ao app"
        acesso, tags = html.index('id="dlg-acesso"'), html.index('id="dlg-tags"')
        self.assertTrue(acesso < html.index('name="a" value="group_link"') < tags)
        self.assertTrue(acesso < html.index("Gerar código de acesso") < tags)

    def test_tags_marcadas_aparecem_no_cabecalho(self):
        with system_context():
            CreatorTag.objects.create(creator=self.c, tag="potencial", set_by=self.g)
        self.assertIn('<span class="chip tag">Potencial</span>', self._ficha())
        self._registrar(a="tag", tag="potencial")  # desmarcar pela janela continua igual
        self.assertNotIn('<span class="chip tag">Potencial</span>', self._ficha())

    # ------------------------------------------------------------ campo único de registro
    def test_visita_com_lembrar_em(self):
        dia = timezone.localdate() + dt.timedelta(days=5)
        self._registrar(a="visit", date="2026-11-20", score="2", note="câmera escura", remind_on=dia.isoformat())
        with system_context():
            v = Visit.objects.get(creator=self.c)
            self.assertEqual((v.date, v.score, v.note), (dt.date(2026, 11, 20), 2, "câmera escura"))
            r = Reminder.objects.get(creator=self.c)
            self.assertEqual((r.due_date, r.text, r.author_id), (dia, "Visita à LIVE: câmera escura", self.g.pk))

    def test_nota_pelo_campo_unico_e_lembrete_so_com_texto(self):
        dia = timezone.localdate() + dt.timedelta(days=1)
        self._registrar(a="note", note="pediu ajuda com luz", remind_on=dia.isoformat())
        with system_context():
            self.assertEqual(Note.objects.get(creator=self.c).body, "pediu ajuda com luz")
            self.assertEqual(Reminder.objects.get(creator=self.c).text, "pediu ajuda com luz")
        self._registrar(a="note", note="", remind_on=dia.isoformat())  # sem texto: nada novo
        with system_context():
            self.assertEqual((Note.objects.filter(creator=self.c).count(), Reminder.objects.filter(creator=self.c).count()), (1, 1))

    def test_parou_de_fazer_live_e_restricao_pelo_campo_unico(self):
        self._registrar(a="stop_reason", reason="viagem", return_date="2026-12-20", note="volta depois das férias")
        self._registrar(a="case_open", kind="banimento", date="2026-11-28", note="conta banida")
        with system_context():
            s = StopReason.objects.get(creator=self.c)
            self.assertEqual((s.reason, s.return_date), ("viagem", dt.date(2026, 12, 20)))
            case = AccountCase.objects.get(creator=self.c)
            self.assertEqual((case.kind, case.opened_on, case.resolved_at), ("banimento", dt.date(2026, 11, 28), None))
        html = self._ficha()
        self.assertIn("⚠️ Banimento aberto desde 28/11", html)
        self.assertIn('id="dlg-caso"', html)
        self.assertNotIn('value="case_open"', html)  # com caso aberto, o tipo some do seletor
        self._registrar(a="case_resolve", case=case.pk, resolution="recurso aceito")
        with system_context():
            self.assertIsNotNone(AccountCase.objects.get(pk=case.pk).resolved_at)
        self.assertNotIn("Banimento aberto desde", self._ficha())

    # ------------------------------------------------------------ linha do tempo
    def test_registros_antigos_aparecem_com_etiqueta_e_filtros(self):
        with system_context():
            Visit.objects.create(creator=self.c, date=dt.date(2026, 10, 3), score=3, note="ótima", author=self.g)
            StopReason.objects.create(creator=self.c, reason="saude", author=self.g)
            AccountCase.objects.create(creator=self.c, kind="restricao", opened_on=dt.date(2026, 9, 1), author=self.g,
                                       resolved_at=timezone.now(), resolved_by=self.g, resolution="liberada")
            kinds = {e.kind for e in timeline(self.c)}
        self.assertTrue({"visita", "motivo", "restricao"} <= kinds)
        html = self._ficha()
        for tag in ('tl-tag k-visita">Visita', 'tl-tag k-motivo">Motivo', 'tl-tag k-restricao">Restrição'):
            self.assertIn(tag, html)
        for label in ("Tudo", "Notas", "Visitas", "Motivos", "Restrições", "Lembretes"):
            self.assertIn(f"\">{label}</button>", html)

    def test_lembretes_abertos_no_topo_da_linha_do_tempo_com_concluir(self):
        with system_context():
            r = Reminder.objects.create(creator=self.c, text="retorno prometido", due_date=timezone.localdate(), author=self.g)
        html = self._ficha()
        topo = html.index('class="list tl-reminders"')
        self.assertTrue(html.index('id="linha-do-tempo"') < topo < html.index('class="list tl"'))
        self.assertIn("Lembrete para hoje", html[topo:])
        self.assertIn("Concluir", html[topo:])
        self._registrar(a="reminder_done", reminder=r.pk)
        with system_context():
            self.assertIsNotNone(Reminder.objects.get(pk=r.pk).done_at)
