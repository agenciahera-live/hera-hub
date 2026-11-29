"""Conquistas de quem entrou antes do app e a rotina diária (passo 5.3, etapa c; plano da Mariana de 26/11/2026).

Números inventados (regra 11 do CLAUDE.md). Os dados "começam" em 01/10/2026, como em produção."""
import datetime as dt
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from core.models import AgencySettings
from core.rls import set_context
from crm.models import Creator
from data.models import MonthlyResult
from engage import achievements as A
from engage.models import Achievement

from . import factories as F

OUT1 = dt.date(2026, 10, 1)
ESTREIA = dt.date(2026, 12, 1)


def _utc(d):
    return dt.datetime.combine(d, dt.time(12), tzinfo=dt.timezone.utc)


class AntesDoAppTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        F.creator(cls.ag, username="base.dados.demo")  # marca o início dos dados da agência em 01/10
        set_context()

    def setUp(self):
        set_context(system=True)
        F.snapshot(Creator.objects.get(username="base.dados.demo"), OUT1, OUT1, diamonds=0)

    def tearDown(self):
        set_context()

    def _estreia(self, d=ESTREIA):
        AgencySettings.objects.filter(agency=self.ag).update(achievements_launch=d)

    def _criador(self, joined, **kw):
        c = F.creator(self.ag, **kw)
        Creator.objects.filter(pk=c.pk).update(joined_at=_utc(joined))
        c.refresh_from_db()
        return c

    def _mes(self, c, month, diamonds, tier):
        return MonthlyResult.objects.create(creator=c, month=month, diamonds=diamonds, source="backstage", tier=tier)

    def _codes(self, c):
        return {a.code: a for a in Achievement.objects.filter(creator=c)}

    def test_antigo_recebe_niveis_e_tempo_de_casa_sem_data_com_o_selo(self):
        self._estreia()
        c = self._criador(dt.date(2025, 1, 10))
        self._mes(c, dt.date(2026, 10, 1), 760_000, tier=7)
        self._mes(c, dt.date(2026, 11, 1), 400_000, tier=6)  # caiu no mês seguinte: o Nível 7 continua
        A.compute(c, today=ESTREIA)
        got = self._codes(c)
        for code in [f"nivel-{n}" for n in range(1, 8)] + ["tempo-1-mes", "tempo-6-meses", "tempo-1-ano", "tempo-18-meses"]:
            self.assertTrue(got[code].before_app, code)
            self.assertIsNone(got[code].achieved_on, code)
            self.assertIsNone(got[code].month, code)
            self.assertEqual(got[code].source, "antes", code)
        self.assertNotIn("nivel-8", got)
        # Melhor mês de um mês que está nos dados fica com a data (não entra no selo "antes do app")
        self.assertEqual(got["melhor-mes-750-mil"].achieved_on, dt.date(2026, 10, 31))
        self.assertFalse(got["melhor-mes-750-mil"].before_app)
        # os marcos do começo não valem para quem entrou antes dos dados
        self.assertFalse({"primeira-live", "cinco-dias-validos", "contagem-14-dias"} & set(got))

    def test_antigo_depois_da_estreia_ganha_com_a_data(self):
        self._estreia()
        c = self._criador(dt.date(2025, 12, 5))
        self._mes(c, dt.date(2026, 10, 1), 50_000, tier=2)
        A.compute(c, today=ESTREIA)
        self._mes(c, dt.date(2026, 12, 1), 160_000, tier=4)
        A.compute(c, today=dt.date(2027, 1, 2))
        got = self._codes(c)
        self.assertTrue(got["nivel-2"].before_app)
        self.assertTrue(got["tempo-6-meses"].before_app)
        self.assertEqual(got["tempo-1-ano"].achieved_on, dt.date(2026, 12, 5))  # depois da estreia: com a data
        self.assertFalse(got["tempo-1-ano"].before_app)
        for code in ("nivel-3", "nivel-4"):  # subiu dois de uma vez em dezembro
            self.assertEqual(got[code].achieved_on, dt.date(2026, 12, 31), code)
            self.assertFalse(got[code].before_app, code)

    def test_quem_entrou_depois_do_inicio_dos_dados_sempre_tem_a_data(self):
        self._estreia()
        c = self._criador(dt.date(2026, 10, 5))
        self._mes(c, dt.date(2026, 10, 1), 50_000, tier=2)
        A.compute(c, today=ESTREIA)
        got = self._codes(c)
        self.assertEqual(got["nivel-2"].achieved_on, dt.date(2026, 10, 31))
        self.assertEqual(got["tempo-1-mes"].achieved_on, dt.date(2026, 11, 5))
        self.assertFalse(any(a.before_app for a in got.values()))

    def test_selo_nao_muda_depois_de_gravado(self):
        self._estreia()
        c = self._criador(dt.date(2025, 1, 10))
        self._mes(c, dt.date(2026, 10, 1), 50_000, tier=2)
        A.compute(c, today=ESTREIA)
        self._estreia(dt.date(2026, 10, 1))  # mudar a data depois não reescreve o que já foi gravado
        self.assertEqual(A.compute(c, today=dt.date(2026, 12, 2)), [])
        self.assertTrue(self._codes(c)["nivel-2"].before_app)

    def test_rotina_so_calcula_a_partir_da_estreia(self):
        c = self._criador(dt.date(2025, 1, 10))
        self._mes(c, dt.date(2026, 10, 1), 50_000, tier=2)
        self.assertEqual(A.daily(self.ag, today=ESTREIA), {})  # data da estreia vazia: nada
        self._estreia()
        self.assertEqual(A.daily(self.ag, today=ESTREIA - dt.timedelta(days=1)), {})  # estreia amanhã: nada ainda
        self.assertFalse(Achievement.objects.filter(creator=c).exists())
        out = A.daily(self.ag, today=ESTREIA)
        self.assertIn(c, out)
        self.assertTrue(all(a.before_app for a in out[c]))

    def test_rotina_diaria_chama_o_calculo(self):
        with mock.patch("engage.achievements.daily", return_value={}) as daily:
            call_command("rotina_diaria", stdout=mock.MagicMock())
        self.assertTrue(daily.called)
