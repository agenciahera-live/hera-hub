"""Ganhos rápidos na ficha do criador (pedido da Mariana de 01/12/2026): cabeçalho com alertas por gravidade, fundo
liso só na gestão, cartões vazios numa linha, mês fechado no "Mês atual" do dia 1 ao 10, semanas de segunda a
domingo e onboarding no topo para novatos. Nenhuma regra nem cálculo muda."""
import datetime as dt
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.access import assign_manager
from core.models import AgencySettings
from core.rls import set_context, system_context
from crm.models import AccountCase, Award, CreatorStatus, Reminder
from data import engine as E
from data.models import MonthlyResult
from web import views_gestao as G

from . import factories as F


def _snaps(c, *periods):
    """Leituras acumuladas do mês: (início, fim, diamantes, horas, dias válidos)."""
    return [F.snapshot(c, a, b, diamonds=d, hours=h, valid_days=v, streams=v) for a, b, d, h, v in periods]


class SemanaASemanaTests(TestCase):
    """Item 6: a linha "01/11–29/11" era o mês inteiro, que chegou numa leitura só."""

    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.c = F.creator(cls.ag, username="semana.demo")
        set_context()

    def tearDown(self):
        set_context()

    def test_mes_numa_leitura_so_aparece_como_acumulado_e_nao_como_semana(self):
        with system_context():
            snaps = _snaps(self.c, (dt.date(2026, 11, 1), dt.date(2026, 11, 29), 90_000, 40, 12))
        rows = G._weeks_for_screen(snaps)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["lumped"])
        self.assertEqual((rows[0]["start"], rows[0]["end"]), (dt.date(2026, 11, 1), dt.date(2026, 11, 29)))

    def test_leitura_diaria_vira_semanas_de_segunda_a_domingo(self):
        nov = dt.date(2026, 11, 1)
        with system_context():
            snaps = _snaps(self.c, (nov, dt.date(2026, 11, 22), 50_000, 20, 8),  # mês importado até domingo 22/11
                           (nov, dt.date(2026, 11, 23), 52_000, 21, 9), (nov, dt.date(2026, 11, 24), 55_000, 23, 10),
                           (nov, dt.date(2026, 11, 25), 55_000, 23, 10))
        rows = G._weeks_for_screen(snaps)
        semana = rows[0]  # a mais recente primeiro
        self.assertEqual((semana["start"], semana["end"]), (dt.date(2026, 11, 23), dt.date(2026, 11, 29)))  # seg a dom
        self.assertTrue(semana["partial"])
        self.assertEqual(semana["until"], dt.date(2026, 11, 25))
        self.assertEqual(semana["iv"].diamonds, 5_000)  # os números são os mesmos de sempre
        self.assertTrue(rows[1]["lumped"])  # 01/11–22/11 chegou de uma vez

    def test_leitura_semanal_fora_da_segunda_mostra_as_datas_reais(self):
        nov = dt.date(2026, 11, 1)
        with system_context():
            snaps = _snaps(self.c, (nov, dt.date(2026, 11, 17), 30_000, 10, 5), (nov, dt.date(2026, 11, 24), 40_000, 14, 7))
        semana = G._weeks_for_screen(snaps)[0]
        self.assertEqual((semana["start"], semana["end"]), (dt.date(2026, 11, 18), dt.date(2026, 11, 24)))
        self.assertFalse(semana["lumped"])


class FichaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        cls.g = F.user(role="gestora", ag=cls.ag)
        cls.u = F.user()
        cls.c = F.creator(cls.ag, username="Ficha.Demo")
        cls.novo = F.creator(cls.ag, username="novato.demo", joined_days_ago=0)
        cls.novo.joined_at = timezone.now() - dt.timedelta(days=3)
        cls.novo.save()
        cls.app = F.creator(cls.ag, username="app.demo", streamer_user=cls.u)
        for c in (cls.c, cls.novo, cls.app):
            assign_manager(c, cls.g)
        set_context()

    def tearDown(self):
        set_context()

    def _ficha(self, c):
        self.client.force_login(self.g)
        return self.client.get(reverse("g_creator", args=[c.pk]))

    # ------------------------------------------------------------ 1 e 2: cabeçalho
    def test_cabecalho_em_minusculas_e_alertas_por_gravidade(self):
        with system_context():
            AccountCase.objects.create(creator=self.c, kind="restricao", opened_on=timezone.localdate() - dt.timedelta(days=1))
            Reminder.objects.create(creator=self.c, text="retorno", due_date=timezone.localdate() - dt.timedelta(days=2))
            type(self.c).objects.filter(pk=self.c.pk).update(status=CreatorStatus.PENDENTE)
        r = self._ficha(self.c)
        self.assertContains(r, '<h1 class="creator-handle">@ficha.demo</h1>', html=False)
        ontem = timezone.localdate() - dt.timedelta(days=1)
        self.assertContains(r, f'<span class="chip red">⚠️ Restrição aberta desde {ontem:%d/%m}</span>', html=False)
        self.assertContains(r, "heraOpen('dlg-caso')")  # botão "Encerrar caso" ao lado do chip
        self.assertContains(r, '<span class="chip yellow">Cadastro pendente</span>', html=False)
        self.assertContains(r, '<span class="chip yellow">Não entrou no app</span>', html=False)
        self.assertContains(r, "Lembrete vencido")
        self.assertContains(r, '<span class="chip gray">Fase:', html=False)

    def test_sem_live_a_partir_de_4_dias_vira_chip_vermelho(self):
        ctx = {"dias_sem_live": 4, "open_case": None}
        with system_context():
            self.assertIn(("red", "Sem LIVE há 4 dias", "sem_live"), G._header_alerts(self.app, ctx, None))
            self.assertFalse([a for a in G._header_alerts(self.app, {"dias_sem_live": 3}, None) if a[0] == "red"])
            self.assertFalse(G._header_alerts(self.app, {"dias_sem_live": None}, None))  # entrou no app, nada a avisar

    # ------------------------------------------------------------ 3: fundo liso só na gestão
    def test_fundo_liso_so_na_gestao(self):
        self.assertContains(self._ficha(self.c), '<html lang="pt-BR" class="gestao">', html=False)
        self.client.force_login(self.u)
        self.assertContains(self.client.get("/"), '<html lang="pt-BR" class="">', html=False)

    # ------------------------------------------------------------ 4: cartões vazios numa linha
    def test_cartoes_vazios_viram_uma_linha_e_voltam_com_conteudo(self):
        r = self._ficha(self.c)
        self.assertContains(r, "Sem campanhas · sem prêmios · plano não montado · Academy sem aulas abertas")
        self.assertNotContains(r, 'id="premios"')
        self.assertContains(r, "Registrar prêmio que o criador ganhou")  # o formulário continua à mão
        with system_context():
            Award.objects.create(agency=self.ag, creator=self.c, title="1º lugar", kind="diamantes", diamonds=1000,
                                 won_on=timezone.localdate())
        r = self._ficha(self.c)
        self.assertContains(r, 'id="premios"')
        self.assertContains(r, "Sem campanhas · plano não montado · Academy sem aulas abertas")

    # ------------------------------------------------------------ 5: mês fechado do dia 1 ao 10
    def test_dia_1_a_10_sem_leitura_mostra_o_mes_fechado(self):
        hoje = dt.date(2026, 12, 3)
        with system_context():
            MonthlyResult.objects.create(creator=self.c, month=dt.date(2026, 11, 1), diamonds=123_456, live_seconds=36_000,
                                         valid_days=11, source="backstage", tier=4)
        with mock.patch("data.engine.tiktok_today", return_value=hoje):
            r = self._ficha(self.c)
        self.assertContains(r, "Novembro (fechado)")
        self.assertContains(r, "123.456")
        self.assertNotContains(r, "Sem dados do mês atual ainda")
        with mock.patch("data.engine.tiktok_today", return_value=dt.date(2026, 12, 11)):
            self.assertContains(self._ficha(self.c), "Sem dados do mês atual ainda")  # depois do dia 10, como antes

    # ------------------------------------------------------------ 7: onboarding no topo
    def test_onboarding_no_topo_da_coluna_principal(self):
        html = self._ficha(self.novo).content.decode()
        self.assertIn("Onboarding · Dia", html)
        self.assertLess(html.index("Onboarding · Dia"), html.index("Mês atual"))
        with system_context():
            st = AgencySettings.objects.get(agency=self.ag)
        self.assertIn(f"/{st.onboarding_valid_days}</span>", html)
        self.assertNotIn("Onboarding · Dia", self._ficha(self.c).content.decode())  # veterano: sem o cartão
