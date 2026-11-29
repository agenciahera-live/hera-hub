"""Conquistas: quando cada uma é ganha (passo 5.3, etapa b; plano da Mariana de 26/11/2026).

Números inventados (regra 11 do CLAUDE.md). Os dados "começam" em 01/10/2026, como em produção."""
import datetime as dt

from django.test import TestCase
from django.utils import timezone

from core.models import AgencySettings
from core.rls import set_context, system_context
from crm.models import Creator, Referral
from data.models import MonthlyResult
from engage import achievements as A
from engage.models import Achievement

from . import factories as F

OUT1 = dt.date(2026, 10, 1)


def _utc(d):
    return dt.datetime.combine(d, dt.time(12), tzinfo=dt.timezone.utc)


class CalculoTests(TestCase):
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

    def _novato(self, joined=dt.date(2026, 10, 5), **kw):
        c = F.creator(self.ag, **kw)
        Creator.objects.filter(pk=c.pk).update(joined_at=_utc(joined))
        c.refresh_from_db()
        return c

    def _mes(self, c, month, diamonds, tier=None):
        return MonthlyResult.objects.create(creator=c, month=month, diamonds=diamonds, source="backstage", tier=tier)

    def _codes(self, c):
        return {a.code: a for a in Achievement.objects.filter(creator=c)}

    # ------------------------------------------------------------ Começo
    def test_comeco_primeira_live_5_dias_e_14_dias_com_a_data_da_leitura(self):
        c = self._novato()
        F.snapshot(c, OUT1, dt.date(2026, 10, 6), hours=0, valid_days=0)
        F.snapshot(c, OUT1, dt.date(2026, 10, 7), hours=2, valid_days=1, streams=1)  # 1ª LIVE em 07/10
        F.snapshot(c, OUT1, dt.date(2026, 10, 12), hours=10, valid_days=4, streams=5)
        F.snapshot(c, OUT1, dt.date(2026, 10, 14), hours=16, valid_days=6, streams=7)  # 5 dias e 15h dentro dos 14 dias
        A.compute(c, today=dt.date(2026, 10, 20))
        got = self._codes(c)
        self.assertEqual(got["primeira-live"].achieved_on, dt.date(2026, 10, 7))
        self.assertEqual(got["cinco-dias-validos"].achieved_on, dt.date(2026, 10, 14))
        self.assertEqual(got["contagem-14-dias"].achieved_on, dt.date(2026, 10, 14))
        self.assertEqual({a.track for a in got.values()}, {"comeco"})
        self.assertFalse(any(a.before_app for a in got.values()))

    def test_comeco_so_para_quem_entrou_depois_do_inicio_dos_dados(self):
        c = self._novato(joined=dt.date(2026, 3, 1))
        F.snapshot(c, OUT1, dt.date(2026, 10, 14), hours=30, valid_days=10, streams=10)
        A.compute(c, today=dt.date(2026, 10, 20))
        self.assertFalse({"primeira-live", "cinco-dias-validos", "contagem-14-dias"} & set(self._codes(c)))

    def test_graduacao_uma_so_e_ouro_no_lugar_e_80_mil_depois_da_janela(self):
        c = self._novato(joined=dt.date(2026, 10, 5))
        self._mes(c, dt.date(2026, 10, 1), 90_000, tier=3)
        self._mes(c, dt.date(2026, 11, 1), 160_000, tier=4)  # 2º mês com 80 mil na janela: não gera outra
        A.compute(c, today=dt.date(2026, 12, 2))
        got = self._codes(c)
        self.assertEqual(got["graduacao"].achieved_on, dt.date(2026, 10, 31))
        self.assertNotIn("graduacao-nivel-ouro", got)
        self.assertNotIn("oitenta-mil-no-mes", got)

        ouro = self._novato(joined=dt.date(2026, 10, 2))
        self._mes(ouro, dt.date(2026, 10, 1), 155_000, tier=4)
        A.compute(ouro, today=dt.date(2026, 11, 3))
        self.assertIn("graduacao-nivel-ouro", self._codes(ouro))
        self.assertNotIn("graduacao", self._codes(ouro))  # não envia os dois

        antigo = self._novato(joined=dt.date(2026, 3, 1))  # janela de 90 dias já passou
        self._mes(antigo, dt.date(2026, 10, 1), 50_000, tier=2)
        self._mes(antigo, dt.date(2026, 11, 1), 85_000, tier=3)
        A.compute(antigo, today=dt.date(2026, 12, 2))
        got = self._codes(antigo)
        # Decisão de 29/11 (B): 80 mil = início do Nível 3, então fica só a conquista do nível
        self.assertNotIn("oitenta-mil-no-mes", got)
        self.assertIn("nivel-3", got)
        self.assertNotIn("graduacao", got)

        st = AgencySettings.objects.get(agency=self.ag)
        st.achievements_merge_levels = False  # chave desligada: as duas cartas, separadas
        st.save()
        separado = self._novato(joined=dt.date(2026, 3, 1))
        self._mes(separado, dt.date(2026, 11, 1), 85_000, tier=3)
        A.compute(separado, today=dt.date(2026, 12, 2))
        got = self._codes(separado)
        self.assertEqual(got["oitenta-mil-no-mes"].achieved_on, dt.date(2026, 11, 30))
        self.assertIn("nivel-3", got)

    # ------------------------------------------------------------ Níveis e Domínio
    def test_niveis_subir_dois_de_uma_vez_conta_os_dois_e_dominio_com_3_meses(self):
        c = self._novato(joined=dt.date(2026, 3, 1))
        self._mes(c, dt.date(2026, 7, 1), 10_000, tier=1)
        self._mes(c, dt.date(2026, 8, 1), 90_000, tier=3)
        self._mes(c, dt.date(2026, 9, 1), 30_000, tier=1)  # caiu: nada some, nada é tirado
        self._mes(c, dt.date(2026, 10, 1), 85_000, tier=3)
        self._mes(c, dt.date(2026, 11, 1), 45_000, tier=2)
        A.compute(c, today=dt.date(2026, 12, 2))
        got = self._codes(c)
        self.assertEqual(got["nivel-1"].achieved_on, dt.date(2026, 7, 31))
        self.assertEqual((got["nivel-2"].achieved_on, got["nivel-3"].achieved_on), (dt.date(2026, 8, 31), dt.date(2026, 8, 31)))
        self.assertNotIn("nivel-4", got)
        self.assertEqual(got["dominio-nivel-2"].achieved_on, dt.date(2026, 11, 30))  # ago, out, nov (sem ser seguidos)
        self.assertNotIn("dominio-nivel-3", got)  # só 2 meses no Nível 3
        self.assertNotIn("dominio-nivel-1", got)
        self.assertEqual((got["nivel-3"].crop_x, got["nivel-3"].crop_y), (-280, -225))  # recorte do catálogo

    def test_mes_corrente_nao_conta(self):
        c = self._novato(joined=dt.date(2026, 3, 1))
        self._mes(c, dt.date(2026, 11, 1), 300_000, tier=5)
        A.compute(c, today=dt.date(2026, 11, 20))
        self.assertFalse({"nivel-5", "melhor-mes-250-mil"} & set(self._codes(c)))

    # ------------------------------------------------------------ Melhor mês
    def test_melhor_mes_marcos_1_milhao_de_novo_e_recorde(self):
        c = self._novato(joined=dt.date(2025, 1, 10))
        for month, d in [(7, 260_000), (8, 1_100_000), (9, 400_000), (10, 1_300_000)]:
            self._mes(c, dt.date(2026, month, 1), d, tier=9)
        A.compute(c, today=dt.date(2026, 11, 3))
        got = self._codes(c)
        self.assertNotIn("melhor-mes-250-mil", got)  # juntou com o Nível 5 (decisão de 29/11, B)
        self.assertEqual(got["melhor-mes-1-milhao"].achieved_on, dt.date(2026, 8, 31))
        self.assertEqual(got["melhor-mes-750-mil"].achieved_on, dt.date(2026, 8, 31))
        self.assertNotIn("melhor-mes-2-milhoes", got)
        self.assertEqual((got["um-milhao-de-novo"].count, got["um-milhao-de-novo"].num), (2, "2×"))
        self.assertEqual((got["recorde-pessoal"].value, got["recorde-pessoal"].num, got["recorde-pessoal"].month),
                         (1_300_000, "1,3M", dt.date(2026, 10, 1)))
        # mês novo: a mesma linha sobe (nunca duplica, nunca desce)
        self._mes(c, dt.date(2026, 11, 1), 1_500_000, tier=9)
        A.compute(c, today=dt.date(2026, 12, 2))
        got = self._codes(c)
        self.assertEqual((got["um-milhao-de-novo"].count, got["recorde-pessoal"].value), (3, 1_500_000))
        self.assertEqual(Achievement.objects.filter(creator=c, code="recorde-pessoal").count(), 1)

    def test_recorde_de_quem_entrou_antes_do_app_so_com_3_meses_no_app(self):
        c = self._novato(joined=dt.date(2025, 1, 10))
        self._mes(c, dt.date(2026, 10, 1), 100_000, tier=3)
        self._mes(c, dt.date(2026, 11, 1), 120_000, tier=3)
        A.compute(c, today=dt.date(2026, 12, 2))
        self.assertNotIn("recorde-pessoal", self._codes(c))
        novato = self._novato(joined=dt.date(2026, 10, 3))
        self._mes(novato, dt.date(2026, 10, 1), 10_000, tier=1)
        self._mes(novato, dt.date(2026, 11, 1), 20_000, tier=1)
        A.compute(novato, today=dt.date(2026, 12, 2))
        self.assertEqual(self._codes(novato)["recorde-pessoal"].value, 20_000)

    def test_marcos_de_melhor_mes_vem_de_configuracoes_e_podem_juntar_com_o_nivel(self):
        # Ligado por padrão (decisão de 29/11, B): 250 mil = início do Nível 5 vira só a conquista do nível
        self.assertTrue(AgencySettings.objects.get(agency=self.ag).achievements_merge_levels)
        c = self._novato(joined=dt.date(2025, 1, 10))
        self._mes(c, dt.date(2026, 10, 1), 760_000, tier=7)
        A.compute(c, today=dt.date(2026, 11, 3))
        got = set(self._codes(c))
        self.assertFalse({"melhor-mes-250-mil", "melhor-mes-500-mil"} & got)
        self.assertIn("melhor-mes-750-mil", got)
        self.assertIn("nivel-7", got)

        st = AgencySettings.objects.get(agency=self.ag)
        st.achievements_merge_levels = False  # chave desligada: os marcos voltam separados
        st.save()
        outro = self._novato(joined=dt.date(2025, 1, 10))
        self._mes(outro, dt.date(2026, 10, 1), 760_000, tier=7)
        A.compute(outro, today=dt.date(2026, 11, 3))
        self.assertTrue({"melhor-mes-250-mil", "melhor-mes-500-mil"} <= set(self._codes(outro)))

    # ------------------------------------------------------------ Tempo de casa
    def test_tempo_de_casa_pela_data_de_entrada(self):
        c = self._novato(joined=dt.date(2023, 8, 31))
        A.compute(c, today=dt.date(2026, 11, 26))
        got = self._codes(c)
        self.assertEqual(got["tempo-1-mes"].achieved_on, dt.date(2023, 9, 30))  # 31 de setembro não existe
        self.assertEqual(got["tempo-18-meses"].achieved_on, dt.date(2025, 2, 28))
        self.assertEqual(got["tempo-3-anos"].achieved_on, dt.date(2026, 8, 31))
        self.assertNotIn("tempo-4-anos", got)
        self.assertEqual({a.track for a in got.values()}, {"casa"})
        # "3 anos" não está no catálogo com recorte fixo: segue a lista de recortes, sem repetir o anterior da trilha
        dois = got["tempo-2-anos"]
        self.assertNotEqual((got["tempo-3-anos"].crop_x, got["tempo-3-anos"].crop_y), (dois.crop_x, dois.crop_y))

    # ------------------------------------------------------------ Indicações
    def test_indicacoes_validas_somadas_e_padrinho_quando_o_indicado_fecha_14_dias(self):
        quem = self._novato(joined=dt.date(2025, 1, 10))
        indicados = []
        for n in range(5):
            r = self._novato(joined=dt.date(2026, 10, 2 + n))
            Referral.objects.create(agency=self.ag, referred=r, referrer=quem, status="valida",
                                    decided_at=_utc(dt.date(2026, 10, 20 + n)))
            indicados.append(r)
        F.snapshot(indicados[2], OUT1, dt.date(2026, 10, 15), hours=20, valid_days=6, streams=6)
        A.compute(quem, today=dt.date(2026, 11, 3))
        got = self._codes(quem)
        self.assertEqual(got["indicacoes-5"].achieved_on, dt.date(2026, 10, 24))
        self.assertNotIn("indicacoes-10", got)
        self.assertEqual(got["padrinho-madrinha"].achieved_on, dt.date(2026, 10, 15))

    def test_grupo_parceiro_fica_fora_da_trilha_indicacoes(self):
        from core.models import PartnerGroup

        g = PartnerGroup.objects.create(agency=self.ag, name="Grupo Parceiro Teste", is_direct=False)
        quem = self._novato(joined=dt.date(2025, 1, 10), partner_group=g)
        for n in range(5):
            r = self._novato(joined=dt.date(2026, 10, 2 + n))
            Referral.objects.create(agency=self.ag, referred=r, referrer=quem, status="valida", decided_at=timezone.now())
        A.compute(quem, today=dt.date(2026, 11, 3))
        self.assertFalse([a for a in self._codes(quem).values() if a.track == "ind"])

    def test_agencia_inteira_sem_quem_saiu(self):
        from crm.models import CreatorStatus

        ativo = self._novato(joined=dt.date(2025, 1, 10))
        saiu = self._novato(joined=dt.date(2025, 1, 10), status=CreatorStatus.SAIU)
        out = A.compute_agency(self.ag, today=dt.date(2026, 11, 3))
        self.assertIn(ativo, out)
        self.assertNotIn(saiu, out)
        self.assertFalse(Achievement.objects.filter(creator=saiu).exists())
        self.assertEqual(A.compute_agency(self.ag, today=dt.date(2026, 11, 3)), {})  # de novo: nada novo

    # ------------------------------------------------------------ nunca some
    def test_conquista_nunca_some_quando_os_numeros_mudam(self):
        c = self._novato(joined=dt.date(2025, 1, 10))
        m = self._mes(c, dt.date(2026, 10, 1), 300_000, tier=5)
        self.assertIn("nivel-5", {a.code for a in A.compute(c, today=dt.date(2026, 11, 3))})
        MonthlyResult.objects.filter(pk=m.pk).update(diamonds=10_000, tier=1)  # leitura refeita, números menores
        self.assertEqual(A.compute(c, today=dt.date(2026, 11, 4)), [])  # nada novo
        got = self._codes(c)
        self.assertEqual(got["nivel-5"].achieved_on, dt.date(2026, 10, 31))
        self.assertIn("nivel-4", got)
        self.assertEqual(A.compute(c, today=dt.date(2026, 11, 5)), [])  # rodar de novo não duplica
