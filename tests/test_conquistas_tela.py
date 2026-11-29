"""Tela Conquistas e prêmios do criador (passo 5.3, etapa d; plano da Mariana de 26/11/2026).

Números inventados (regra 11 do CLAUDE.md). Os dados "começam" em 01/10/2026, como em produção."""
import datetime as dt
import re

from django.test import TestCase
from django.urls import reverse

from core.access import assign_manager
from core.models import AgencySettings
from core.rls import set_context, system_context
from crm import awards
from crm.models import Creator, CreatorPrivate, Referral
from data import engine as E
from data.models import GroupRule, MonthlyResult
from engage import achievement_screen as AS
from engage import achievements as A
from engage.tom import verificar_tom
from web import panel

from . import factories as F

OUT1 = dt.date(2026, 10, 1)


def _utc(d):
    return dt.datetime.combine(d, dt.time(12), tzinfo=dt.timezone.utc)


class TelaConquistasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        set_context(system=True)
        cls.ag = F.agency()
        base = F.creator(cls.ag, username="base.dados.demo")  # marca o início dos dados da agência em 01/10
        F.snapshot(base, OUT1, OUT1, diamonds=0)
        cls.ua = F.user()
        cls.a = F.creator(cls.ag, username="antiga.demo", streamer_user=cls.ua)
        Creator.objects.filter(pk=cls.a.pk).update(joined_at=_utc(dt.date(2025, 1, 10)))
        cls.a.refresh_from_db()
        MonthlyResult.objects.create(creator=cls.a, month=OUT1, diamonds=520_000, source="backstage", tier=7)
        cls.ub = F.user()
        cls.b = F.creator(cls.ag, username="outra.demo", streamer_user=cls.ub)
        cls.g = F.user(role="gestora", ag=cls.ag)
        cls.admin = F.user(role="admin", ag=cls.ag)
        assign_manager(cls.a, cls.g)
        set_context()

    def tearDown(self):
        set_context()

    def _estreia(self, d=dt.date(2026, 11, 1)):
        AgencySettings.objects.filter(agency=self.ag).update(achievements_launch=d)

    def _calcular(self, c, today=dt.date(2026, 11, 3)):
        with system_context():
            A.compute(c, today=today)

    def _ctx(self):
        with system_context():
            return (AgencySettings.objects.get(agency=self.ag), E.tier_rules(self.ag),
                    list(GroupRule.objects.filter(agency=self.ag)), A.data_start(self.ag))

    # ------------------------------------------------------------ entrada na tela
    def test_sem_estreia_a_tela_nao_existe(self):
        self.client.force_login(self.ua)
        self.assertEqual(self.client.get(reverse("achievements")).status_code, 404)
        self.assertNotContains(self.client.get("/"), "🏅 Conquistas")
        self.assertNotContains(self.client.get(reverse("profile")), "Conquistas e prêmios")

    def test_depois_da_estreia_cartao_no_meu_progresso_link_no_perfil_e_a_tela(self):
        self._estreia(dt.date(2026, 11, 1))
        self._calcular(self.a)
        self.client.force_login(self.ua)
        home = self.client.get("/")
        self.assertContains(home, "🏅 Conquistas")
        self.assertContains(home, "ver todas e os prêmios")
        self.assertContains(self.client.get(reverse("profile")), "🏅 Conquistas e prêmios")
        tela = self.client.get(reverse("achievements"))
        self.assertContains(tela, "Conquistas e prêmios")
        for txt in ["Níveis", "Nível 7", "Tempo de casa", "1 ano de Hera", "Antes do app", "Próximas", "Prêmios"]:
            self.assertContains(tela, txt)
        self.assertNotContains(tela, "Nível 8</b>Antes do app")
        # cartas "antes do app" (sem data) na ordem natural da trilha
        html = tela.content.decode()
        pos = [html.index(f"<b>{n}</b>") for n in ["1 mês de Hera", "3 meses de Hera", "6 meses de Hera", "1 ano de Hera", "18 meses de Hera"]]
        self.assertEqual(pos, sorted(pos))
        # nada de ranking, meta, relatório e o resto do verificador de tom; nem as palavras vetadas no plano
        texto = re.sub(r"<(script|style)\b.*?</\1>", " ", tela.content.decode(), flags=re.S)  # só o que aparece na tela
        texto = re.sub(r"<[^>]+>", " ", texto)
        texto = texto.split("Conquistas e prêmios", 1)[1]
        self.assertEqual(verificar_tom(texto), [])
        for palavra in ["perdeu", "faltou", "quase", "teria ganho", "faltam"]:
            self.assertNotIn(palavra, texto.lower())

    def test_o_criador_ve_so_as_dele(self):
        self._estreia()
        self._calcular(self.a)
        self.client.force_login(self.ub)
        tela = self.client.get(reverse("achievements"))
        self.assertNotContains(tela, "Nível 7")
        self.assertNotContains(tela, "Antes do app")

    # ------------------------------------------------------------ Próximas
    def test_proximas_do_novato_e_depois_dos_14_dias(self):
        st, rules, groups, start = self._ctx()
        with system_context():
            c = F.creator(self.ag, username="novato.demo")
            Creator.objects.filter(pk=c.pk).update(joined_at=_utc(dt.date(2026, 11, 2)))
            c.refresh_from_db()
            no_inicio = AS.upcoming(c, {"primeira-live"}, st, rules, groups, start, dt.date(2026, 11, 6))
            depois = AS.upcoming(c, {"primeira-live", "cinco-dias-validos", "contagem-14-dias"}, st, rules, groups, start,
                                 dt.date(2026, 11, 20))
            sem_14 = AS.upcoming(c, {"primeira-live", "cinco-dias-validos"}, st, rules, groups, start, dt.date(2026, 11, 20))
        # nos 14 dias: o próximo marco do começo, sem nível; no máximo 3
        self.assertEqual([x[1] for x in no_inicio], ["cinco-dias-validos", "tempo-1-mes", "padrinho-madrinha"])
        self.assertEqual(no_inicio[2][2], "")  # prêmio de Indicações nunca aparece antes
        self.assertEqual([x[1] for x in depois], ["graduacao", "nivel-2", "tempo-1-mes"])
        self.assertEqual(depois[0][2], "Troféu de graduação")
        # os 14 dias já passaram sem fechar a contagem: ela some sem aviso
        self.assertNotIn("contagem-14-dias", [x[1] for x in sem_14])

    def test_proximas_de_quem_ja_esta_no_diamante(self):
        st, rules, groups, start = self._ctx()
        have = {f"nivel-{n}" for n in range(1, 8)} | {"tempo-1-ano", "tempo-18-meses", "tempo-1-mes", "tempo-3-meses", "tempo-6-meses"}
        with system_context():
            got = AS.upcoming(self.a, have, st, rules, groups, start, dt.date(2026, 11, 3))
        # sem Graduação (janela passou) e sem "80 mil num mês" (juntou com o Nível 3); 500 mil juntou com o Nível 7
        self.assertEqual([x[1] for x in got], ["nivel-8", "melhor-mes-750-mil", "tempo-2-anos"])
        self.assertEqual(AS._prize_hint("nivel-5", st, rules, groups), "Placa de 250 mil")  # 250 mil juntou com o Nível 5
        self.assertEqual(AS._prize_hint("nivel-4", st, rules, groups), "Troféu Ouro")
        self.assertEqual(AS._prize_hint("melhor-mes-1-milhao", st, rules, groups), "Placa de 1 milhão")
        self.assertEqual(AS._prize_hint("melhor-mes-750-mil", st, rules, groups), "")

    def test_indicacoes_padrinho_ou_madrinha_pela_escolha_no_perfil(self):
        self._estreia()
        with system_context():
            r = F.creator(self.ag, username="indicada.demo")
            Creator.objects.filter(pk=r.pk).update(joined_at=_utc(dt.date(2026, 10, 2)))
            Referral.objects.create(agency=self.ag, referred=r, referrer=self.a, status="valida", decided_at=_utc(dt.date(2026, 10, 9)))
            F.snapshot(r, OUT1, dt.date(2026, 10, 15), hours=20, valid_days=6, streams=6)
        self._calcular(self.a)
        self.client.force_login(self.ua)
        self.assertContains(self.client.get(reverse("achievements")), "PADRINHO/A")
        self.client.post(reverse("profile"), {"whatsapp": "", "godparent": "madrinha"})
        with system_context():
            self.assertEqual(CreatorPrivate.objects.get(creator=self.a).godparent, "madrinha")
        tela = self.client.get(reverse("achievements"))
        self.assertContains(tela, "MADRINHA")
        self.assertContains(tela, "<b>Madrinha</b>", html=False)

    # ------------------------------------------------------------ Prêmios
    def test_premio_aparece_so_depois_da_aprovacao_com_a_situacao_da_entrega(self):
        self._estreia()
        with system_context():
            aw = awards.register(self.a, self.g, "1º lugar", "pix", dt.date(2026, 11, 10), campaign_name="Cruzeiro Demo", value="250,50")
            recusado = awards.register(self.a, self.g, "Faixa de 10 mil", "diamantes", dt.date(2026, 11, 11),
                                       campaign_name="Outra Demo", diamonds=1000)
        self.client.force_login(self.ua)
        self.assertNotContains(self.client.get(reverse("achievements")), "Cruzeiro Demo")
        with system_context():
            panel.decide(aw.approval, self.admin, "aprovar")
            panel.decide(recusado.approval, self.admin, "recusar")
        tela = self.client.get(reverse("achievements"))
        self.assertContains(tela, "Pix de R$ 250,50")
        self.assertContains(tela, "1º lugar · Cruzeiro Demo")
        self.assertContains(tela, "A Hera vai entregar")
        self.assertNotContains(tela, "Outra Demo")  # não aprovado nunca aparece
        with system_context():
            aw.refresh_from_db()
            awards.deliver(aw, self.admin, dt.date(2026, 11, 20))
        self.assertContains(self.client.get(reverse("achievements")), "Entregue em 20/11/2026")
        self.client.force_login(self.ub)
        self.assertNotContains(self.client.get(reverse("achievements")), "Cruzeiro Demo")  # nem de outra pessoa
