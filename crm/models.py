from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from core.models import Agency, PartnerGroup

User = settings.AUTH_USER_MODEL


class CreatorStatus(models.TextChoices):
    PENDENTE = "pendente", "Cadastro pendente"
    CONVIDADO = "convidado", "Convidado"
    ATIVO = "ativo", "Ativo"
    EM_SAIDA = "em_saida", "Em saída (aviso prévio)"
    SAIU = "saiu", "Saiu"
    ANONIMIZADO = "anonimizado", "Anonimizado"


# Trilhas do Playbook. O cadastro do criador só sugere; quem define é a gestão.
TRACKS = [
    ("primeira_live", "Primeira LIVE"),
    ("outra_agencia", "Veio de outra agência"),
    ("nivel_publico", "Já tem nível e público"),
]

# Nichos do roteiro de onboarding. O roteiro é o mesmo para todos; por nicho mudam o teste do D2, o que entra
# no lugar da batalha no D4 e os ganchos de conversa (o guia de cada nicho está em engage/playbook.py:NICHE_GUIDE).
NICHES = [
    ("gamer", "Gamer"),
    ("bate_papo", "Bate-papo e lifestyle"),
    ("musica", "Música e talento"),
    ("fe_educacao", "Fé, educação e conteúdo de nicho"),
    ("sem_aparecer", "Quem não quer aparecer muito"),
    ("outro", "Outro"),
]
BATTLES = [("", "Não sei ainda"), ("sim", "Faz ou topa batalha"), ("nao", "Não faz batalha")]

# Motivo de quem parou ou saiu (visão, "Regras de contato da carteira"). Saúde: só a categoria, sem detalhes.
STOP_REASONS = [
    ("viagem", "Viagem"),
    ("saude", "Saúde"),
    ("trabalho_estudo", "Trabalho ou estudo"),
    ("tecnico", "Problema técnico"),
    ("desmotivou", "Desmotivou"),
    ("pessoal", "Problema pessoal"),
    ("outra_agencia", "Outra agência"),
    ("nao_respondeu", "Não respondeu"),
    ("outro", "Outro"),
]
# "Desmotivou" pede o porquê.
STOP_DETAILS = [
    ("poucos_diamantes", "Poucos diamantes"),
    ("pouco_publico", "Pouco público"),
    ("nao_sabe", "Não sabe o que fazer na LIVE"),
    ("vergonha", "Vergonha"),
    ("outro", "Outro"),
]


class Creator(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="creators")
    tiktok_id = models.CharField("ID do criador (TikTok)", max_length=32)
    display_name = models.CharField("nome", max_length=120)
    username = models.CharField("@ atual", max_length=120)
    user = models.OneToOneField(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="creator")
    status = models.CharField(max_length=20, choices=CreatorStatus.choices, default=CreatorStatus.PENDENTE)
    joined_at = models.DateTimeField("entrada na agência (UTC)", null=True, blank=True)
    first_live_at = models.DateField("1ª LIVE (aprox.)", null=True, blank=True)
    first_live_planned = models.DateField("data combinada para a 1ª LIVE", null=True, blank=True)
    partner_group = models.ForeignKey(PartnerGroup, null=True, blank=True, on_delete=models.SET_NULL)
    recruited_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="recruited",
                                     verbose_name="recrutadora")
    referred_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="referrals",
                                    verbose_name="indicado por (criador da Hera)",
                                    help_text="Base do Indique e ganhe: qual criador da agência indicou esta pessoa.")
    track = models.CharField("trilha (definida pela gestão)", max_length=20, choices=TRACKS, blank=True)
    track_suggested = models.CharField("trilha sugerida pelo cadastro", max_length=20, choices=TRACKS, blank=True)
    niche = models.CharField("nicho", max_length=60, choices=NICHES, blank=True)
    does_battles = models.CharField("faz batalha", max_length=3, choices=BATTLES, blank=True,
                                    help_text="Quem não faz batalha recebe as alternativas do roteiro (co-host, convidado, desafio com o chat).")
    suggested_agent_email = models.CharField("Agente no Backstage (sugestão de carteira)", max_length=200, blank=True)
    bio = models.TextField("sobre mim", blank=True)
    confirmed_username = models.BooleanField(default=False)
    app_tester = models.BooleanField("participa do teste do app", default=False,
                                     help_text="Marcado pelas sócias na tela Teste do app (passo 3.7).")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("agency", "tiktok_id")]
        ordering = ["display_name"]

    def __str__(self):
        return f"{self.display_name} (@{self.username})"

    @property
    def first_name(self):
        return (self.display_name or self.username).split(" ")[0]

    def days_in_agency(self, today=None):
        if not self.joined_at:
            return None
        today = today or timezone.now().date()
        return (today - self.joined_at.date()).days + 1

    def current_manager(self):
        """Quem cuida do criador: a gestora parceira do grupo, se o grupo tiver uma (etapa 6); senão, a carteira."""
        if self.partner_group_id:
            from core.models import Membership

            m = (Membership.objects.filter(agency_id=self.agency_id, role="gestor_parceira", active=True,
                                           partner_group_id=self.partner_group_id).select_related("user").order_by("pk").first())
            if m:
                return m.user
        a = self.assignments.filter(valid_to__isnull=True).select_related("manager").first()
        return a.manager if a else None


class CreatorPrivate(models.Model):
    """Dados pessoais com acesso mínimo (LGPD)."""

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="private")
    whatsapp = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    whatsapp_group_url = models.URLField("link do grupo individual no WhatsApp", blank=True,
                                         help_text="Link de convite do grupo do streamer com a gestora (chat.whatsapp.com/...).")
    # Aniversário: só dia e mês (o ano não é pedido). Informado no primeiro acesso ou pela gestão.
    birth_day = models.PositiveSmallIntegerField("dia do aniversário", null=True, blank=True)
    birth_month = models.PositiveSmallIntegerField("mês do aniversário", null=True, blank=True)
    # Indique e ganhe (passo 4.7): o link de indicação do app do TikTok, que o próprio criador cola e guarda
    referral_link = models.URLField("link de indicação (Indique e ganhe)", blank=True)
    # Conquistas (passo 5.3): como a carta de Indicações chama o criador; ele escolhe no Perfil (vazio = Padrinho/Madrinha)
    GODPARENT = [("padrinho", "Padrinho"), ("madrinha", "Madrinha")]
    godparent = models.CharField("carta de Indicações: Padrinho ou Madrinha", max_length=10, choices=GODPARENT, blank=True)
    # Avaliação da Mariana de 02/12/2026: o cartão "Conte um pouco sobre você" da tela inicial some quando o criador
    # responde ou fecha (3-B); o botão do resumo do mês some depois que ele abre o resumo daquele mês (5-A).
    about_card_closed_at = models.DateTimeField("fechou o cartão do Sobre mim em", null=True, blank=True)
    summary_seen_month = models.DateField("último resumo do mês aberto", null=True, blank=True)


class CreatorUsername(models.Model):
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="usernames")
    username = models.CharField(max_length=120)
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("creator", "username")]


class PortfolioAssignment(models.Model):
    """Carteira gestora ↔ creator, com histórico. Atribuição pelas sócias (decisão 29/09); criador novo entra na
    carteira da gestora padrão (`automatic`, decisão de 01/12/2026; ver core.access.auto_assign_new)."""

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="assignments")
    manager = models.ForeignKey(User, on_delete=models.CASCADE, related_name="portfolio")
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    assigned_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                    verbose_name="quem atribuiu")
    automatic = models.BooleanField("carteira automática (gestora padrão)", default=False)

    class Meta:
        indexes = [models.Index(fields=["manager", "valid_to"])]


class Absence(models.Model):
    """A gestora avisou "Hoje não trabalho" (visão, "Ausência da gestora").

    Os itens do dia passam para o dia seguinte, na ordem da fila. Os que não podem esperar (D10, D12, D14, encerramento,
    batalha oficial e restrição) vão para quem cobre: uma sócia (a recrutadora deixou de cobrir em 16/12/2026). Quem cobre enxerga a carteira dela
    só nesse dia (no banco: função hera_covers). Cancelar ("Voltei") não apaga: fica a data do cancelamento."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="absences")
    manager = models.ForeignKey(User, on_delete=models.CASCADE, related_name="absences", verbose_name="gestora")
    day = models.DateField("dia")
    cover = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="covering",
                              verbose_name="quem cobre", help_text="Vazio = as sócias.")
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-day", "-id"]
        indexes = [models.Index(fields=["cover", "day"])]
        constraints = [models.UniqueConstraint(fields=["manager", "day"], condition=models.Q(cancelled_at__isnull=True),
                                               name="uma_ausencia_ativa_por_gestora_por_dia")]


TAG_CHOICES = [
    ("novo", "Novo"),
    ("potencial", "Potencial"),
    ("alto_desempenho", "Alto desempenho"),
    ("inativo", "Inativo"),
    ("risco", "Risco"),
    ("monitoria", "Precisa de monitoria"),
    ("crescimento", "Em crescimento"),
]


class CreatorTag(models.Model):
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="tags")
    tag = models.CharField(max_length=30, choices=TAG_CHOICES)
    set_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("creator", "tag")]


class Note(models.Model):
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class OneOnOne(models.Model):
    """Registro de 1:1 com os 7 blocos do Playbook e o cabeçalho da visão (passo 4.2; regras em crm/one_on_one.py).

    O print da conversa não é enviado ao app (decisão de 19/11/2026): a gestora guarda no drive dela e marca
    `print_saved`. Sem registro completo, o 1:1 não conta."""

    CHANNELS = [("ligacao", "Ligação"), ("video", "Vídeo"), ("audio", "Áudio"), ("mensagem", "Mensagem")]
    MIN_ACTIONS = 2  # visão: plano com 2 a 3 ações

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="one_on_ones")
    manager = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)  # quem registrou
    conducted_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", verbose_name="quem conduziu")
    channel = models.CharField("canal", max_length=10, choices=CHANNELS, blank=True)
    print_saved = models.BooleanField("guardei o print da conversa no meu drive", default=False)
    notes = models.TextField("anotações", blank=True)
    date = models.DateField(default=timezone.localdate)
    tier_at = models.PositiveSmallIntegerField(null=True, blank=True)
    b1_performance = models.TextField("1. Performance da semana/mês", blank=True)
    b2_constancia = models.TextField("2. Constância e agenda", blank=True)
    b3_qualidade = models.TextField("3. Qualidade de conteúdo", blank=True)
    b4_monetizacao = models.TextField("4. Monetização", blank=True)
    b5_dificuldades = models.TextField("5. Dificuldades do creator", blank=True)
    b7_next_date = models.DateField("7. Próximo 1:1", null=True, blank=True)
    reviewed_previous_plan = models.BooleanField("revisei o plano anterior", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]

    @property
    def missing(self):
        """O que falta para o 1:1 contar (vazio = completo)."""
        out = []
        if not self.channel:
            out.append("canal")
        names = ["1. Performance", "2. Constância", "3. Qualidade", "4. Monetização", "5. Dificuldades"]
        blocks = [self.b1_performance, self.b2_constancia, self.b3_qualidade, self.b4_monetizacao, self.b5_dificuldades]
        out += [n for n, b in zip(names, blocks) if not (b or "").strip()]
        if len(self.actions.all()) < self.MIN_ACTIONS:
            out.append(f"6. Plano ({self.MIN_ACTIONS} ações ou mais)")
        if self.b7_next_date is None:
            out.append("7. Próximo 1:1")
        if not self.print_saved:
            out.append("print guardado")
        return out

    @property
    def complete(self):
        return not self.missing

    @property
    def conductor(self):
        return self.conducted_by or self.manager


class ActionItem(models.Model):
    one_on_one = models.ForeignKey(OneOnOne, null=True, blank=True, on_delete=models.CASCADE, related_name="actions")
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="action_items")
    action = models.CharField("6. Ação", max_length=240)
    owner = models.CharField("responsável", max_length=80)
    due_date = models.DateField("prazo")
    done = models.BooleanField(default=False)


class Contact(models.Model):
    """Cada mensagem que a gestora marcou como enviada ("Enviei").

    Mensagem editada (decisão da Mariana de 23/11/2026, 1-B): a gestora pode mudar o texto pronto antes de enviar. O envio
    fica marcado como "editada", com o texto original ao lado do enviado e o motivo (opcional), para as sócias analisarem
    no Painel e no grupo. `body` é sempre o texto que saiu."""

    EDIT_REASONS = [("info", "Corrigir uma informação"), ("tom", "Ajustar o tom"), ("situacao", "Situação específica deste criador"),
                    ("outro", "Outro")]

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="contacts")
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    channel = models.CharField(max_length=20, default="whatsapp")
    template_code = models.CharField(max_length=40, blank=True)
    body = models.TextField(blank=True)
    sent_at = models.DateTimeField(default=timezone.now)
    responded_at = models.DateTimeField(null=True, blank=True)
    edited = models.BooleanField("enviada editada", default=False)
    original_body = models.TextField("texto original (antes da edição)", blank=True)
    edit_reason = models.CharField("motivo da edição", max_length=12, choices=EDIT_REASONS, blank=True)
    edit_note = models.CharField("detalhe do motivo", max_length=240, blank=True)

    class Meta:
        ordering = ["-sent_at"]


class CadenceState(models.Model):
    """Cadência de não-resposta (+24h, +2d, +3d, +5d)."""

    STEPS = [(1, "+24h"), (2, "+2 dias"), (3, "+3 dias"), (4, "+5 dias")]
    STEP_OFFSETS_H = {1: 24, 2: 48, 3: 72, 4: 120}
    STEP_TEMPLATE = {1: "NR-24H", 2: "NR-2D", 3: "NR-3D", 4: "NR-5D"}

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="cadence")
    started_at = models.DateTimeField(default=timezone.now)
    step = models.PositiveSmallIntegerField(default=1, choices=STEPS)
    resolved_at = models.DateTimeField(null=True, blank=True)

    @property
    def due_at(self):
        return self.started_at + timezone.timedelta(hours=self.STEP_OFFSETS_H[self.step])


class OnboardingItem(models.Model):
    ANCHORS = [("entrada", "Dia de casa"), ("primeira_live", "Dia do desafio (a partir da 1ª LIVE)")]
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    code = models.CharField(max_length=30)
    label = models.CharField(max_length=120)
    anchor = models.CharField(max_length=20, choices=ANCHORS, default="entrada")
    day = models.PositiveSmallIntegerField()
    auto_rule = models.CharField(max_length=30, blank=True, help_text="streams>=N, battles>=1, meta_onboarding")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        unique_together = [("agency", "code")]

    def __str__(self):
        return self.label


class CreatorOnboarding(models.Model):
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="onboarding")
    item = models.ForeignKey(OnboardingItem, on_delete=models.CASCADE)
    done = models.BooleanField(default=False)
    auto = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = [("creator", "item")]


class ExitRecord(models.Model):
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="exits")
    requested_at = models.DateField(default=timezone.localdate)
    within_free_period = models.BooleanField("antes de 15 dias", default=False)
    reason_code = models.CharField("motivo", max_length=20, choices=STOP_REASONS, blank=True)
    reason = models.TextField("motivo declarado (detalhe)", blank=True)
    action = models.CharField(
        max_length=40,
        choices=[("excluida", "Excluída do sistema pela agência"), ("aviso_previo", "Aviso prévio pelo app"), ("detectada", "Detectada na importação")],
        default="aviso_previo",
    )
    notice_ends_at = models.DateField(null=True, blank=True)
    return_eligible_at = models.DateField(null=True, blank=True)
    anonymize_at = models.DateField(null=True, blank=True)
    reviewed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-requested_at"]


class AccessCode(models.Model):
    """Código de acesso ao app. A gestão gera e envia no grupo individual; o criador usa em "Primeiro acesso"
    (ou para criar uma senha nova). Cada código vale uma vez, e gerar outro cancela o anterior."""

    MAX_ATTEMPTS = 5
    ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem I, O, 0 e 1, que se confundem
    LENGTH = 8

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="access_codes")
    code = models.CharField(max_length=12)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField("cancelado em", null=True, blank=True)
    failed_attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def display(self):
        return f"{self.code[:4]}-{self.code[4:]}"

    def is_active(self, now=None):
        return self.used_at is None and self.revoked_at is None and self.expires_at > (now or timezone.now())


class Reply(models.Model):
    """O criador respondeu a uma mensagem ("Respondeu") ou escreveu por conta própria ("O criador me escreveu").
    Cada registro é uma linha nova: nada é sobrescrito."""

    KINDS = [("respondeu", "Respondeu"), ("escreveu", "O criador escreveu")]
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="replies")
    kind = models.CharField(max_length=12, choices=KINDS)
    contact = models.ForeignKey(Contact, null=True, blank=True, on_delete=models.SET_NULL, related_name="replies")
    note = models.TextField("o que disse (resumo)", blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]


class StopReason(models.Model):
    """Motivo de quem parou de fazer LIVE, registrado pela gestão. Se houver data de volta, os alertas esperam até lá."""

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="stop_reasons")
    reason = models.CharField("motivo", max_length=20, choices=STOP_REASONS)
    detail = models.CharField("por que desmotivou", max_length=20, choices=STOP_DETAILS, blank=True)
    return_date = models.DateField("data de volta informada", null=True, blank=True)
    note = models.TextField("observação", blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]


class Reminder(models.Model):
    """Lembrete com data ("retorno prometido até dia 15"). Entra na fila da gestora no dia marcado."""

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="reminders")
    text = models.CharField("lembrete", max_length=240)
    due_date = models.DateField("para o dia")
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["due_date", "id"]


class BattleRecord(models.Model):
    """Registro de uma batalha agendada depois que ela aconteceu, feito pela gestão.
    Serve para calibrar as próximas (oponente, rounds, resultado). O criador não vê."""

    RESULTS = [("venceu", "Venceu"), ("perdeu", "Perdeu"), ("empate", "Empate"), ("nao_aconteceu", "Não aconteceu")]
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="battle_records")
    request = models.ForeignKey("engage.BattleRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="records", verbose_name="pedido de batalha ligado")
    date = models.DateField("data da batalha")
    opponent = models.CharField("oponente (@ e agência)", max_length=120, blank=True)
    rounds = models.PositiveSmallIntegerField("rounds", default=1)
    result = models.CharField("resultado", max_length=15, choices=RESULTS)
    diamonds = models.PositiveIntegerField("diamantes do criador na batalha", null=True, blank=True)
    opponent_diamonds = models.PositiveIntegerField("diamantes do oponente", null=True, blank=True)
    note = models.TextField("observação para as próximas", blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date", "-id"]


class AccountCase(models.Model):
    """Restrição ou banimento na conta do criador no TikTok. Enquanto estiver aberto, fica no primeiro bloco da fila;
    no 4º dia sem solução, sobe para as sócias (rotina diária)."""

    KINDS = [("restricao", "Restrição"), ("banimento", "Banimento")]
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="account_cases")
    kind = models.CharField("tipo", max_length=12, choices=KINDS, default="restricao")
    opened_on = models.DateField("aberto em", default=timezone.localdate)
    note = models.TextField("o que aconteceu", blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    escalated_at = models.DateTimeField("subiu para as sócias em", null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution = models.CharField("como terminou", max_length=240, blank=True)
    resolved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-opened_on", "-id"]

    def days_open(self, today=None):
        return ((today or timezone.localdate()) - self.opened_on).days + 1


class Visit(models.Model):
    """Visita da gestora a uma LIVE do criador, com nota de 1 a 3. Alimenta a sugestão de visita da fila."""

    SCORES = [(1, "1 · precisa de ajuda"), (2, "2 · no caminho"), (3, "3 · muito boa")]
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="visits")
    date = models.DateField("dia da visita", default=timezone.localdate)
    score = models.PositiveSmallIntegerField("nota", choices=SCORES)
    note = models.TextField("o que viu (cenário, câmera, áudio, interação, batalha, diretrizes)", blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date", "-id"]


class AlertDismissal(models.Model):
    """Item da fila adiado pela gestora, com motivo. Até a data, o item não volta para a fila."""

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="dismissals")
    code = models.CharField(max_length=40)
    reason = models.CharField("motivo do adiamento", max_length=240, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    until = models.DateTimeField()
    by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)


# ------------------------------------------------------------------ painel das sócias (etapa 4, passo 4.1)
class ApprovalRequest(models.Model):
    """Pedido de decisão às sócias (visão, princípio 9 e "As aprovações viram uma lista no painel").

    Neste passo: manter ou encerrar um criador, pedido pela gestora a partir da fila. Campanha nova e premiação
    entram nos passos 4.5 e 4.6 (por isso o criador pode ficar vazio). Só as sócias decidem; nada é apagado."""

    KINDS = [("manter_encerrar", "Manter ou encerrar"), ("campanha", "Campanha nova"), ("premiacao", "Premiação"),
             ("conquista", "Conquista")]
    DECISIONS = {"manter_encerrar": [("manter", "Manter"), ("encerrar", "Encerrar")],
                 "premiacao": [("aprovar", "Aprovar"), ("recusar", "Não aprovar")],
                 # passo 5.3: conquista especial e marco antigo de Melhor mês (engage/achievement_admin.py)
                 "conquista": [("aprovar", "Aprovar"), ("recusar", "Não aprovar")]}
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="approvals")
    creator = models.ForeignKey(Creator, null=True, blank=True, on_delete=models.CASCADE, related_name="approvals")
    kind = models.CharField(max_length=20, choices=KINDS, default="manter_encerrar")
    reason = models.CharField("motivo (item da fila)", max_length=160, blank=True)
    item_code = models.CharField(max_length=40, blank=True)
    note = models.TextField("observação de quem pediu", blank=True)
    requested_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    requested_at = models.DateTimeField(default=timezone.now)
    decision = models.CharField(max_length=20, blank=True)
    decision_note = models.TextField("observação da decisão", blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-requested_at"]

    @property
    def pending(self):
        return not self.decided_at

    @property
    def decision_label(self):
        return dict(self.DECISIONS.get(self.kind, [])).get(self.decision, self.decision)


class SentCheck(models.Model):
    """Sorteio semanal de 5 "Enviei" para as sócias conferirem no grupo individual (visão, "Conferência por sorteio")."""

    RESULTS = [("", "A conferir"), ("estava", "Conferi: estava lá"), ("nao_achei", "Não encontrei")]
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="sent_checks")
    week = models.DateField("segunda da semana do sorteio")
    contact = models.ForeignKey("Contact", on_delete=models.CASCADE, related_name="checks")
    manager = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+", verbose_name="quem marcou Enviei")
    result = models.CharField(max_length=12, choices=RESULTS, blank=True)
    note = models.CharField(max_length=240, blank=True)
    checked_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [("week", "contact")]
        ordering = ["week", "id"]


class QueueDay(models.Model):
    """Retrato da fila do dia de cada gestora, tirado pela rotina das 6h, para o painel medir a fila concluída.

    Guarda só os criadores com mensagem na fila (o @ não sai daqui); concluir = "Enviei" ou "Adiar" no mesmo dia."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="queue_days")
    manager = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    day = models.DateField()
    creator_ids = models.JSONField(default=list)
    items = models.PositiveIntegerField("itens na fila (mensagens e tarefas)", default=0)
    overflow = models.PositiveIntegerField("mensagens acima do teto", default=0)

    class Meta:
        unique_together = [("agency", "manager", "day")]


class RiskSignal(models.Model):
    """Sinal de risco de um criador Diamante marcado pela gestora a partir da conversa (Playbook, seção 5; passo 4.3).

    Vale por 30 dias (decisão da Mariana de 19/11/2026); o registro fica na linha do tempo. Só a gestão vê."""

    KINDS = [("demorou", "Demorou a responder"), ("tom", "Mudou o tom"), ("outra_agencia", "Falou de outra agência"),
             ("reclamou", "Reclamou de algo")]
    VALID_DAYS = 30
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="risk_signals")
    kind = models.CharField(max_length=20, choices=KINDS)
    note = models.CharField("observação", max_length=240, blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]


# ------------------------------------------------------------------ Indique e ganhe (passo 4.7; regras em crm/referrals.py)
class ReferralBand(models.Model):
    """Faixa do regulamento do Indique e ganhe (novembro de 2026): no mês N da pessoa indicada, horas E dias válidos
    mínimos e o bônus. Vale a maior faixa atingida, sem somar. Editável em Configurações (nada fixo no código)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="referral_bands")
    program_month = models.PositiveSmallIntegerField("mês da pessoa indicada (1, 2 ou 3)")
    min_hours = models.PositiveSmallIntegerField("horas de LIVE no mês")
    min_valid_days = models.PositiveSmallIntegerField("dias válidos no mês")
    amount = models.DecimalField("bônus (R$)", max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["program_month", "min_hours"]
        verbose_name = "faixa do Indique e ganhe"
        verbose_name_plural = "faixas do Indique e ganhe"

    def __str__(self):
        return f"Mês {self.program_month}: {self.min_hours}h e {self.min_valid_days} dias → R$ {self.amount}"


class Referral(models.Model):
    """Uma indicação do Indique e ganhe: quem indicou (`referrer`) e a pessoa indicada (`referred`).

    Nasce quando a gestão preenche "indicado por" na ficha (decisão da Mariana de 22/11/2026, 1A). O app confere sozinho
    o que dá para conferir (`auto_issue`: já fez parte da Hera, grupo parceiro); o resto as sócias conferem e marcam
    válida ou não validada. Quem indicou vê só a situação, nunca os números da pessoa indicada.
    Só o sistema e as sócias gravam (RLS em web/migrations/0014)."""

    STATUSES = [("", "Em andamento"), ("valida", "Válida"), ("nao_validada", "Não validada")]
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="referrals")
    referred = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="referral", verbose_name="pessoa indicada")
    referrer = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="referrals_made", verbose_name="quem indicou")
    registered_at = models.DateTimeField("registrada em", default=timezone.now)
    registered_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    late = models.BooleanField("registrada depois da entrada", default=False)
    auto_issue = models.CharField("o que o app encontrou", max_length=160, blank=True)
    status = models.CharField(max_length=14, choices=STATUSES, blank=True, default="")
    reason = models.CharField("motivo (não validada)", max_length=240, blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-registered_at"]


class ReferralBonus(models.Model):
    """Bônus de uma indicação em um mês fechado (Mês 1, 2, 3) ou o bônus único de graduação. Calculado pela rotina
    diária com os dados do Backstage; `amount` 0 = o mês não gerou bônus, com o motivo em forma de fato.
    Quem indicou lê os dele; só as sócias e o financeiro leem todos; a gestora não vê valores."""

    KINDS = [("m1", "Mês 1"), ("m2", "Mês 2"), ("m3", "Mês 3"), ("grad", "Graduação")]
    referral = models.ForeignKey(Referral, on_delete=models.CASCADE, related_name="bonuses")
    kind = models.CharField(max_length=4, choices=KINDS)
    month = models.DateField("mês apurado")
    amount = models.DecimalField("bônus (R$)", max_digits=8, decimal_places=2, default=0)
    reason = models.CharField("por que não gerou bônus", max_length=200, blank=True)
    computed_at = models.DateTimeField(default=timezone.now)
    paid_at = models.DateField("pago em", null=True, blank=True)
    paid_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    receipt_at = models.DateField("recibo assinado recebido em", null=True, blank=True)
    receipt_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        unique_together = [("referral", "kind")]
        ordering = ["month", "kind"]


class Award(models.Model):
    """Premiação de campanha (passo 4.6; decisões da Mariana de 23/11/2026).

    O criador não pede prêmio: a Hera envia quando ele ganha. A gestora ou uma sócia registra na ficha o que ganhou,
    o tipo (diamantes na LIVE ou Pix), o valor e a data; as sócias aprovam todo prêmio (pedido `ApprovalRequest`
    "premiacao", que só elas decidem, também no banco); depois a entrega: diamantes na LIVE (gestora ou sócia marca a
    data) ou Pix (financeiro ou sócia marca "pago em", com recibo preenchido e "recibo recebido").
    O criador lê só os dele já aprovados pelas sócias (`approved_on`; RLS em web/migrations/0016 e 0019)."""

    # "outro" (22/12/2026): brinde, produto ou prêmio extra combinado; o "o que ganhou" descreve o prêmio, valor opcional
    KINDS = [("diamantes", "Diamantes na LIVE"), ("pix", "Pix"), ("outro", "Outro (brinde, produto)")]
    # Troféu e placa só nascem das conquistas (passo 5.3, engage/achievement_admin.py), nunca do formulário da ficha.
    ALL_KINDS = KINDS + [("trofeu", "Troféu"), ("placa", "Placa")]
    PHYSICAL = ("trofeu", "placa")
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="awards")
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="awards")
    campaign = models.ForeignKey("engage.Campaign", null=True, blank=True, on_delete=models.SET_NULL, related_name="awards")
    campaign_name = models.CharField("campanha (texto)", max_length=120, blank=True,
                                     help_text="Preenchido com o nome da campanha escolhida, ou escrito quando ela não está no app.")
    title = models.CharField("o que ganhou", max_length=160, help_text="Ex.: 1º lugar, faixa de 50 mil diamantes")
    kind = models.CharField("tipo", max_length=10, choices=ALL_KINDS)
    # Prêmio de conquista (troféu, placa, Pix de Indicações, diamantes da Conquista especial): a conquista que o gerou
    achievement = models.ForeignKey("engage.Achievement", null=True, blank=True, on_delete=models.SET_NULL, related_name="awards")
    diamonds = models.PositiveIntegerField("diamantes", null=True, blank=True)
    value = models.DecimalField("valor (R$)", max_digits=10, decimal_places=2, null=True, blank=True)
    won_on = models.DateField("ganhou em")
    note = models.CharField("observação", max_length=240, blank=True)
    registered_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    registered_at = models.DateTimeField(default=timezone.now)
    approval = models.OneToOneField(ApprovalRequest, null=True, blank=True, on_delete=models.SET_NULL, related_name="award")
    # Gravado quando as sócias aprovam (web/panel.py:decide). É o que deixa o criador ver o prêmio na tela Conquistas e
    # prêmios (passo 5.3, decisão 2A de 23/11/2026): o banco só mostra ao criador o prêmio dele com esta data.
    approved_on = models.DateField("aprovado pelas sócias em", null=True, blank=True)
    delivered_on = models.DateField("entregue em (LIVE ou Pix)", null=True, blank=True)
    delivered_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    receipt_at = models.DateField("recibo assinado recebido em", null=True, blank=True)
    receipt_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-won_on", "-registered_at"]

    @property
    def status(self):
        ap = self.approval
        if ap is None or not ap.decided_at:
            return "aguardando"
        if ap.decision != "aprovar":
            return "recusada"
        return "entregue" if self.delivered_on else "a_entregar"

    STATUS_LABELS = {"aguardando": "Aguardando as sócias", "recusada": "Não aprovada", "a_entregar": "A entregar", "entregue": "Entregue"}

    @property
    def status_label(self):
        return self.STATUS_LABELS[self.status]

    @property
    def prize_label(self):
        if self.kind in self.PHYSICAL:
            return self.title  # "Troféu Ouro", "Placa de 1 milhão"...
        if self.kind == "outro":  # o "o que ganhou" já descreve o prêmio (ex.: 1º lugar · kit de iluminação)
            return "Brinde ou produto"
        if self.kind == "pix":
            return f"Pix de R$ {self.value:.2f}".replace(".", ",") if self.value is not None else "Pix"
        return f"{self.diamonds:,} diamantes na LIVE".replace(",", ".") if self.diamonds else "Diamantes na LIVE"

    @property
    def where(self):
        return self.campaign.name if self.campaign_id else self.campaign_name


class ShippingAddress(models.Model):
    """Endereço para receber troféu e placa (passo 5.3; decisão da Mariana de 26/11/2026, item 1). O próprio criador
    preenche no Perfil quando tem prêmio físico a receber; leem só ele, as sócias e o financeiro (a gestora nunca).
    Mesmas regras do Pix (RLS em web/migrations/0020). Apagado na anonimização (LGPD)."""

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="shipping")
    recipient = models.CharField("quem recebe", max_length=160)
    cep = models.CharField("CEP (só números)", max_length=8)
    street = models.CharField("rua", max_length=160)
    number = models.CharField("número", max_length=20)
    complement = models.CharField("complemento", max_length=80, blank=True)
    district = models.CharField("bairro", max_length=80)
    city = models.CharField("cidade", max_length=80)
    state = models.CharField("estado (UF)", max_length=2)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def one_line(self):
        comp = f", {self.complement}" if self.complement else ""
        cep = f"{self.cep[:5]}-{self.cep[5:]}" if len(self.cep) == 8 else self.cep
        return f"{self.recipient} · {self.street}, {self.number}{comp} · {self.district} · {self.city}/{self.state} · CEP {cep}"


class ReferralExclusion(models.Model):
    """"Fora do Indique e ganhe" (passo 5.3; plano de 26/11/2026). Só as sócias ligam ou desligam, sempre com o motivo
    (ex.: contrato diferenciado). Ligada: some para o criador a área Indique e ganhe, a trilha Indicações e as Próximas
    dela; nenhuma conquista ou prêmio dessa trilha é gerado; os selos já conquistados continuam. O criador não vê a
    marcação. Grupo parceiro (Lunow, Impulse) já fica de fora sem marcação (crm/referrals.py:eligible).
    RLS em web/migrations/0020: quem vê o criador lê; só as sócias gravam."""

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="referral_exclusion")
    active = models.BooleanField("fora do Indique e ganhe", default=True)
    reason = models.CharField("motivo", max_length=240)
    changed_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    changed_at = models.DateTimeField(default=timezone.now)


class PixInfo(models.Model):
    """Dados para receber por Pix (Indique e ganhe, passo 4.7; premiações, passo 4.6). Decisão da Mariana de 22/11/2026:
    ficam no app. Só o próprio criador grava; só ele, as sócias e o financeiro leem (RLS em web/migrations/0015).
    A gestora não vê. Apagados na anonimização (LGPD)."""

    KEY_TYPES = [("cpf", "CPF"), ("email", "E-mail"), ("telefone", "Celular"), ("aleatoria", "Chave aleatória")]
    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="pix")
    full_name = models.CharField("nome completo (como no CPF)", max_length=160)
    cpf = models.CharField("CPF (só números)", max_length=11)
    key_type = models.CharField("tipo de chave Pix", max_length=10, choices=KEY_TYPES)
    key = models.CharField("chave Pix", max_length=140)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def cpf_masked(self):
        return f"***.{self.cpf[3:6]}.***-{self.cpf[-2:]}" if len(self.cpf) == 11 else "***"

    @property
    def cpf_display(self):
        c = self.cpf
        return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else c

    @property
    def key_masked(self):
        k = self.key
        if self.key_type == "cpf":
            return self.cpf_masked
        if self.key_type == "email" and "@" in k:
            user, dom = k.split("@", 1)
            return f"{user[:2]}***@{dom}"
        return f"***{k[-4:]}" if len(k) > 4 else "***"


class AboutQuestion(models.Model):
    """Pergunta do "Sobre mim" do Perfil (avaliação da Mariana de 02/12/2026, item 11). As sócias editam e acrescentam
    em Configurações; para tirar uma pergunta, desmarque "ativa" (as respostas ficam guardadas). Regras em crm/about.py."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="about_questions")
    text = models.CharField("pergunta", max_length=160)
    help = models.CharField("exemplo (aparece apagadinho no campo)", max_length=120, blank=True)
    order = models.PositiveSmallIntegerField("ordem", default=0)
    active = models.BooleanField("ativa", default=True)

    class Meta:
        ordering = ["order", "pk"]
        verbose_name = "pergunta do Sobre mim"
        verbose_name_plural = "perguntas do Sobre mim"

    def __str__(self):
        return self.text


class AboutAnswer(models.Model):
    """Resposta do criador no "Sobre mim". Opcional. Só o próprio criador grava; leem ele, a gestora dele (ou a gestora
    parceira do grupo) e as sócias (RLS em web/migrations/0024). Apagada na anonimização (LGPD)."""

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="about_answers")
    question = models.ForeignKey(AboutQuestion, on_delete=models.PROTECT, related_name="answers")
    text = models.CharField("resposta", max_length=300)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("creator", "question")]
        verbose_name = "resposta do Sobre mim"


# ------------------------------------------------------------------ 1:1 marcado pelo app (02/12/2026, item 9)
class MeetingSlot(models.Model):
    """Disponibilidade semanal da gestora (ou da gestora parceira) para o 1:1 marcado pelo criador no app.
    Ex.: terça, das 14:00 às 17:00 → conversas de 30 minutos às 14:00, 14:30... Regras em crm/meetings.py."""

    WEEKDAYS = [(0, "segunda"), (1, "terça"), (2, "quarta"), (3, "quinta"), (4, "sexta"), (5, "sábado"), (6, "domingo")]
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    manager = models.ForeignKey(User, on_delete=models.CASCADE, related_name="meeting_slots")
    weekday = models.PositiveSmallIntegerField("dia da semana", choices=WEEKDAYS)
    start = models.TimeField("das")
    end = models.TimeField("até")

    class Meta:
        ordering = ["weekday", "start"]


class MeetingDayOff(models.Model):
    """Dia em que a gestora não atende 1:1 pelo app (feriado, folga). Os espaços desse dia somem para o criador."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    manager = models.ForeignKey(User, on_delete=models.CASCADE, related_name="meeting_days_off")
    day = models.DateField("dia")

    class Meta:
        unique_together = [("manager", "day")]
        ordering = ["day"]


class MeetingBooking(models.Model):
    """1:1 marcado pelo próprio criador no app (decisões da Mariana de 02/12/2026: todos os criadores; 1 por mês;
    pelo Meet, com o link enviado no grupo individual; 30 minutos; marcar com 3 dias de antecedência; remarcar ou
    cancelar até 3 horas antes; lembrete um dia antes). Depois da conversa, a gestora registra o 1:1 na ficha como
    sempre (`OneOnOne`). RLS em web/migrations/0025."""

    STATUS = [("marcado", "Marcado"), ("cancelado", "Cancelado"), ("remarcado", "Remarcado")]
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="meetings")
    manager = models.ForeignKey(User, on_delete=models.PROTECT, related_name="meetings")
    starts_at = models.DateTimeField("começa")
    minutes = models.PositiveSmallIntegerField(default=30)
    status = models.CharField(max_length=10, choices=STATUS, default="marcado")
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reminded_at = models.DateTimeField("lembrete do dia anterior enviado", null=True, blank=True)

    class Meta:
        ordering = ["starts_at"]
        verbose_name = "1:1 marcado pelo app"


# ------------------------------------------------------------------ leads de recrutamento (16/12/2026)
# Especificação da Mariana (versão 3, 16/12/2026). Regras em crm/leads.py; RLS em web/migrations/0027.
# Um @ é um lead só; cada tentativa de conversão é um atendimento (no máximo um aberto por vez). O telefone fica numa
# tabela própria (LeadContact), que só a recrutadora que atende e a sócia leem.
LEAD_STATUS = [
    ("novo", "Novo"),
    ("primeiro_contato", "Primeiro contato enviado"),  # especificação v4 (21/12/2026)
    ("em_conversa", "Em conversa no WhatsApp"),
    ("sem_resposta", "Não respondeu no WhatsApp"),
    ("live_teste_agendada", "Live teste agendada"),
    ("fez_live_teste", "Fez live teste"),
    ("agenciado", "Aprovado(a) / agenciado(a)"),
    ("sem_interesse", "Sem interesse"),
    ("nao_elegivel", "Não elegível (menor, outra agência…)"),
]
LEAD_POTENTIAL = [("alto", "Alto"), ("a_conferir", "A conferir"), ("baixo", "Baixo")]


class LeadChannel(models.Model):
    """Canal de origem de um atendimento (lista configurável pelas sócias em Configurações)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="lead_channels")
    code = models.SlugField("código", max_length=30, help_text="O nome que a rotina usa (ex.: julia). Não mude depois de usar.")
    name = models.CharField("nome", max_length=80)
    routine_only = models.BooleanField(
        "só a rotina usa", default=False,
        help_text="Marcado (conta oficial e Julia): só a rotina dos leads usa este canal; a recrutadora não escolhe.")
    asks_account = models.BooleanField("pede a conta de TikTok usada", default=False)
    detail_required = models.BooleanField("pede o detalhe da origem (obrigatório)", default=False)
    detail_label = models.CharField("como pedir o detalhe", max_length=80, blank=True, help_text="Ex.: Quem indicou")
    active = models.BooleanField("ativo", default=True)
    order = models.PositiveSmallIntegerField("ordem", default=0)

    class Meta:
        unique_together = [("agency", "code")]
        ordering = ["order", "name"]
        verbose_name = "canal de origem dos leads"
        verbose_name_plural = "canais de origem dos leads"

    def __str__(self):
        return self.name


class Lead(models.Model):
    """Pessoa que a Hera tenta trazer como criador. A análise de perfil pertence ao lead (não ao atendimento)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="leads")
    username = models.CharField("@ do TikTok", max_length=120, blank=True,
                                help_text="Sempre com @, em minúsculas. Vazio só enquanto o criador não tem TikTok.")
    instagram = models.CharField("@ do Instagram", max_length=120, blank=True)
    name = models.CharField("nome", max_length=160, blank=True)
    link = models.URLField("link do perfil", max_length=300, blank=True)
    potential = models.CharField("potencial do perfil", max_length=12, choices=LEAD_POTENTIAL, blank=True)
    potential_reason = models.CharField("motivo do potencial", max_length=300, blank=True)
    niche = models.CharField("nicho", max_length=120, blank=True)
    followers = models.PositiveIntegerField("seguidores", null=True, blank=True)
    does_live = models.BooleanField("já faz live", null=True, blank=True)
    profile_analyzed_on = models.DateField("perfil analisado em", null=True, blank=True)
    # Recrutadora do atendimento atual. Serve ao RLS do telefone e das observações (web/migrations/0027).
    current_recruiter = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                          verbose_name="recrutadora atual")
    agenciado_on = models.DateField("agenciado em", null=True, blank=True)
    # limpeza dos dados pessoais pela rotina diária (decisão de 21/12/2026; AgencySettings.lead_anonymize_after_days)
    anonymized_on = models.DateField("dados pessoais apagados em", null=True, blank=True)
    creator = models.ForeignKey(Creator, null=True, blank=True, on_delete=models.SET_NULL, related_name="leads",
                                verbose_name="criador da Hera")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "lead"
        verbose_name_plural = "leads"
        constraints = [
            models.UniqueConstraint(Lower("username"), "agency", condition=~models.Q(username=""),
                                    name="crm_lead_username_unico"),
            models.UniqueConstraint(Lower("instagram"), "agency", condition=~models.Q(instagram=""),
                                    name="crm_lead_instagram_unico"),
        ]

    def __str__(self):
        return self.username or f"Instagram {self.instagram}"

    @property
    def handle(self):
        return self.username or (f"{self.instagram} (Instagram)" if self.instagram else "—")


class LeadContact(models.Model):
    """Telefone do lead (dado pessoal): só a recrutadora que atende e a sócia leem (RLS em web/migrations/0027)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    lead = models.OneToOneField(Lead, on_delete=models.CASCADE, related_name="contact")
    whatsapp = models.CharField("WhatsApp", max_length=20, blank=True, help_text="Só dígitos, com DDD, sem o 55.")
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def incomplete(self):
        return bool(self.whatsapp) and len(self.whatsapp) < 10


class LeadAttendance(models.Model):
    """Uma tentativa de conversão do lead. O primeiro atendimento nunca é apagado e define a origem inicial."""

    ORIGIN = [("rotina", "Rotina (conta oficial)"), ("julia", "Julia"), ("recrutadora", "Recrutadora")]
    OPENED = [("novo", "Lead novo"), ("assumido", "Assumido de outra recrutadora"),
              ("reaberto", "Voltou pela rotina"), ("socia", "Reaberto pela sócia")]
    END = [("agenciado", "Agenciado"), ("liberado", "Liberado (outra pessoa assumiu)"), ("encerrado", "Encerrado")]

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="attendances")
    channel = models.ForeignKey(LeadChannel, on_delete=models.PROTECT, related_name="+", verbose_name="canal de origem")
    origin = models.CharField("originado por", max_length=12, choices=ORIGIN)
    originated_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                      help_text="Quando quem originou foi uma recrutadora.")
    recruiter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="lead_attendances", verbose_name="recrutadora")
    account_used = models.CharField("conta de TikTok usada", max_length=120, blank=True)
    origin_detail = models.CharField("detalhe da origem", max_length=200, blank=True)
    opened_as = models.CharField(max_length=10, choices=OPENED, default="novo")
    started_on = models.DateField("iniciado em")
    ended_on = models.DateField("encerrado em", null=True, blank=True)
    end_reason = models.CharField("motivo do encerramento", max_length=10, choices=END, blank=True)
    freed_on = models.DateField("ficou livre em", null=True, blank=True)
    # campos da recrutadora
    status = models.CharField(max_length=20, choices=LEAD_STATUS, default="novo")
    status_since = models.DateField("status desde")
    last_activity_at = models.DateTimeField("última atividade da recrutadora", null=True, blank=True)
    # Primeira vez que a recrutadora tirou o lead de "Novo" (qualquer status). Gravado uma vez; a rotina e a base de
    # criadores nunca gravam (especificação v4, 21/12/2026).
    first_contact_at = models.DateTimeField("primeiro contato em", null=True, blank=True)
    next_step = models.CharField("próximo passo", max_length=300, blank=True)
    next_contact_on = models.DateField("próximo contato", null=True, blank=True)
    reached_conversation = models.BooleanField("chegou a conversar", default=False)
    agenciado_confirmed = models.BooleanField("agenciado confirmado pela base de criadores", default=False)
    # dados da rotina nesta tentativa (somente leitura na tela)
    summary = models.TextField("resumo da conversa", blank=True)
    qualified = models.BooleanField("qualificado", null=True, blank=True)
    qualification = models.TextField("qualificação", blank=True)
    best_time = models.CharField("melhor horário de contato", max_length=120, blank=True)
    lead_on = models.DateField("lead em", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["pk"]  # ordem das tentativas = ordem em que foram abertas (a data de início pode ser corrigida)
        verbose_name = "atendimento de lead"
        verbose_name_plural = "atendimentos de leads"
        constraints = [models.UniqueConstraint(fields=["lead"], condition=models.Q(ended_on__isnull=True),
                                               name="crm_lead_um_atendimento_aberto")]


class LeadNote(models.Model):
    """Observação da recrutadora: com data e autora; ninguém apaga nem edita. Só a limpeza da rotina diária apaga, no
    lead parado há 12 meses sem virar criador (crm/leads.py:anonymize_stale, decisão de 21/12/2026)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="notes")
    attendance = models.ForeignKey(LeadAttendance, null=True, blank=True, on_delete=models.SET_NULL, related_name="notes")
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    body = models.TextField("observação")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class LeadEvent(models.Model):
    """Histórico do lead: abertura e encerramento de atendimentos, status, próximo contato e as correções da sócia
    (quem, quando, valor antigo e novo). Autor vazio = a rotina ou o sistema."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="events")
    attendance = models.ForeignKey(LeadAttendance, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")
    kind = models.CharField(max_length=30)
    author = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    old = models.CharField("antes", max_length=200, blank=True)
    new = models.CharField("depois", max_length=200, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at", "-pk"]


INVITE_STATUS = [("a_enviar", "A enviar"), ("enviado", "Enviado"), ("recusado", "Recusado")]


class LeadInvite(models.Model):
    """Convite de agência enviado à mão no Backstage (seção 4 da especificação dos leads; regras em crm/invites.py).

    Um por @ do TikTok, ligado ao lead pelo @. Não guarda o código do criador: ele expira em 10 minutos e o controle
    fica no Backstage (pedido da Mariana, 16/12/2026). Só as sócias e a recrutadora que atende o lead veem (RLS em
    web/migrations/0029)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="lead_invites")
    username = models.CharField("@ do TikTok", max_length=120, help_text="Sempre com @, em minúsculas.")
    channel_code = models.CharField("canal de origem", max_length=30, blank=True)
    received_on = models.DateField("recebido em")
    status = models.CharField(max_length=16, choices=INVITE_STATUS, default="a_enviar")
    marked_at = models.DateTimeField("marcado em", null=True, blank=True, help_text="Quando foi marcado enviado ou recusado.")
    marked_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", verbose_name="marcado por")
    notified_at = models.DateTimeField("criador avisado em", null=True, blank=True, help_text="A rotina avisou o criador no chat.")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                   help_text="Vazio = veio da rotina; preenchido = a recrutadora marcou pela ficha do lead.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["received_on", "pk"]
        verbose_name = "convite de agência"
        verbose_name_plural = "convites de agência"
        constraints = [models.UniqueConstraint(Lower("username"), "agency", name="crm_leadinvite_username_unico")]

    def __str__(self):
        return f"{self.username} ({self.get_status_display()})"


# ------------------------------------------------------------------ recrutamento: dados do Backstage (etapa 2, 21/12/2026)
# Regras do fechamento: HERA\creator-hub\Hera hub - area recrutamento\Regras_Fechamento_Recrutadoras_Hera.md.
# O recruta é de quem enviou o convite no Backstage (e-mail do agente); o criador é sempre identificado pelo ID do
# Backstage, nunca pelo @. Regras em crm/recruitment.py; só as sócias e a rotina leem e gravam (web/migrations/0030).
AGENT_KIND = [
    ("recrutadora", "Recrutadora"),
    ("conta_principal", "Conta principal da Hera (as sócias confirmam cada recruta)"),
    ("outra_origem", "Outra origem (não conta para recrutadora)"),
]


class RecruiterAgent(models.Model):
    """Tabela agente → pessoa, cadastrada pelas sócias em Configurações (nunca no código)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    kind = models.CharField("tipo", max_length=20, choices=AGENT_KIND, default="recrutadora")
    email = models.CharField("e-mail de quem convida no Backstage", max_length=200, blank=True,
                             help_text="Como aparece em Gerenciar criadores (quem enviou o convite).")
    manager_name = models.CharField("nome como Gerente no Backstage", max_length=120, blank=True,
                                    help_text="Como aparece na tela Atividade do criador (ex.: Fe Sou).")
    recruiter = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                                  verbose_name="recrutadora", help_text="Só para o tipo Recrutadora.")
    label = models.CharField("nome da origem", max_length=120, blank=True, help_text="Ex.: Impulse, Lunow, Biancca.")
    active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "agente do Backstage (de quem é cada recruta)"
        verbose_name_plural = "agentes do Backstage (de quem é cada recruta)"
        ordering = ["kind", "email"]
        constraints = [
            models.UniqueConstraint(Lower("email"), "agency", condition=~models.Q(email=""), name="crm_agent_email_unico"),
            models.UniqueConstraint(Lower("manager_name"), "agency", condition=~models.Q(manager_name=""),
                                    name="crm_agent_gerente_unico"),
        ]

    def __str__(self):
        return self.email or self.manager_name or self.label

    def clean(self):
        from django.core.exceptions import ValidationError

        self.email = (self.email or "").strip().lower()
        self.manager_name = (self.manager_name or "").strip()
        if not self.email and not self.manager_name:
            raise ValidationError("Preencha o e-mail de quem convida, o nome de Gerente, ou os dois.")
        if self.kind == "recrutadora" and not self.recruiter_id:
            raise ValidationError({"recruiter": "Escolha a recrutadora deste agente."})
        if self.kind != "recrutadora" and self.recruiter_id:
            raise ValidationError({"recruiter": "A recrutadora só vale para o tipo Recrutadora. Deixe em branco."})


ATTRIBUTION_STATUS = [
    ("recrutadora", "De uma recrutadora"),
    ("fora", "Não é de recrutadora"),
    ("pendente", "A confirmar pelas sócias"),
    ("nao_mapeado", "Agente não mapeado"),
]


class RecruitAttribution(models.Model):
    """De quem é cada recruta: um por criador (ID do Backstage). Automático pelo e-mail de quem convidou; a conta
    principal e o agente não mapeado esperam as sócias. O que as sócias confirmam a importação não muda."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    tiktok_id = models.CharField("ID do criador (Backstage)", max_length=32)
    username = models.CharField("@ mais recente", max_length=120, blank=True)
    creator = models.ForeignKey(Creator, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    invited_by_email = models.CharField("convidado por", max_length=200, blank=True)
    joined_at = models.DateTimeField("entrada (UTC)", null=True, blank=True)
    status = models.CharField(max_length=12, choices=ATTRIBUTION_STATUS, default="pendente")
    recruiter = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                                  verbose_name="recrutadora")
    by_partners = models.BooleanField("confirmado pelas sócias", default=False)
    confirmed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("agency", "tiktok_id")]
        ordering = ["-joined_at", "pk"]


class RecruitMonth(models.Model):
    """Recruta no mês (porta recrutas_mes): Gerenciar criadores + Dados do criador. Um por criador e mês."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    month = models.DateField("mês (dia 1)")
    tiktok_id = models.CharField("ID do criador (Backstage)", max_length=32)
    username = models.CharField(max_length=120, blank=True)
    creator = models.ForeignKey(Creator, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    invited_by_email = models.CharField("convidado por", max_length=200, blank=True)
    joined_at = models.DateTimeField("entrada (UTC)", null=True, blank=True)
    group_name = models.CharField("grupo", max_length=120, blank=True)
    left = models.BooleanField("saiu da agência", default=False)
    lives = models.PositiveIntegerField("LIVEs no mês", default=0)
    valid_days = models.PositiveIntegerField("dias válidos no mês", default=0)
    diamonds = models.BigIntegerField("diamantes no mês", default=0)
    diamonds_source = models.CharField("fonte dos diamantes", max_length=20, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("agency", "month", "tiktok_id")]
        ordering = ["month", "joined_at", "pk"]


class CreatorEvaluation(models.Model):
    """Avaliado no mês pelo Backstage (porta atividade_criador): selo "Qualificado" da Taxa de início de LIVE
    qualificada de 14 dias. O app não recalcula a janela."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    month = models.DateField("mês avaliado (dia 1)")
    tiktok_id = models.CharField("ID do criador (Backstage)", max_length=32)
    username = models.CharField(max_length=120, blank=True)
    creator = models.ForeignKey(Creator, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    manager_name = models.CharField("Gerente no Backstage", max_length=120, blank=True)
    joined_on = models.DateField("entrou em", null=True, blank=True)
    valid_days_14d = models.PositiveSmallIntegerField("dias válidos em 14 dias", default=0)
    qualified = models.BooleanField("qualificado", default=False)
    left_on = models.DateField("saída em", null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("agency", "month", "tiktok_id")]
        ordering = ["month", "joined_on", "pk"]


BACKSTAGE_INVITE_STATUS = [("convidado", "Convidado"), ("entrou", "Entrou"), ("saiu", "Saiu"), ("removido", "Removido"),
                           ("recusado", "Recusado"), ("expirado", "Expirado")]


class BackstageInvite(models.Model):
    """Gerenciar convites do Backstage (abas Convidados, Saíram e Removidos), para a performance."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    username = models.CharField(max_length=120)
    tiktok_id = models.CharField("ID do criador (Backstage)", max_length=32, blank=True)
    name = models.CharField("nome", max_length=160, blank=True)
    invited_by_email = models.CharField("convidado por", max_length=200, blank=True)
    status = models.CharField(max_length=12, choices=BACKSTAGE_INVITE_STATUS)
    invited_on = models.DateField("convidado em")
    joined_on = models.DateField("entrou em", null=True, blank=True)
    left_on = models.DateField("saiu em", null=True, blank=True)
    exit_reason = models.CharField("motivo da saída", max_length=300, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-invited_on", "pk"]
        constraints = [models.UniqueConstraint(Lower("username"), "agency", "invited_on", name="crm_convite_backstage_unico")]


class JuliaFunnelDay(models.Model):
    """Contadores do dia da Julia (porta funil_julia)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    day = models.DateField("dia")
    sent = models.PositiveIntegerField("disparos", default=0)
    replied = models.PositiveIntegerField("responderam", default=0)
    qualified = models.PositiveIntegerField("qualificados", default=0)
    codes = models.PositiveIntegerField("códigos", default=0)
    test_lives = models.PositiveIntegerField("live teste", default=0)
    signed = models.PositiveIntegerField("agenciados", default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("agency", "day")]
        ordering = ["day"]


CLOSING_STATE = [("aberto", "Aberto"), ("aguardando_ok", "Aguardando o OK das sócias"), ("fechado", "Fechado (com o OK)"),
                 ("pago", "Pago")]
CLOSING_LINE_KIND = [("primeira_live", "Comissão 1: 1ª LIVE"), ("ativo", "Comissão 2: criador ativo"),
                     ("graduacao", "Comissão 3: graduação"), ("ajuste", "Ajuste ou bonificação")]


class RecruiterClosing(models.Model):
    """Fechamento de uma recrutadora num mês. Na etapa 2 só recebe os meses já pagos fora do app
    (porta fechamentos_historicos, `source="historico"`); o cálculo e a tela do fechamento são da etapa 3."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    recruiter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+", verbose_name="recrutadora")
    month = models.DateField("mês (dia 1)")
    state = models.CharField("estado", max_length=14, choices=CLOSING_STATE, default="aberto")
    source = models.CharField("origem", max_length=10, choices=[("historico", "Pago fora do app"), ("app", "Calculado no app")],
                              default="app")
    rule_text = models.TextField("regra usada", blank=True)
    fixed = models.DecimalField("fixo", max_digits=10, decimal_places=2, default=0)
    gross = models.DecimalField("bruto", max_digits=10, decimal_places=2, default=0)
    inss = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    irrf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    iss = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    withholdings = models.DecimalField("retenções", max_digits=10, decimal_places=2, default=0)
    net = models.DecimalField("líquido", max_digits=10, decimal_places=2, default=0)
    paid_on = models.DateField("pago em", null=True, blank=True)
    document = models.CharField("RPA ou NF nº", max_length=120, blank=True)
    snapshot = models.JSONField("retrato do OK", default=dict, blank=True)
    closed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("agency", "recruiter", "month")]
        ordering = ["-month", "recruiter_id"]


class RecruiterClosingLine(models.Model):
    """Uma linha do fechamento. As linhas "ativo" e "graduacao" de meses fechados ou pagos formam as listas de
    comissão 2 e 3 já pagas (pelo ID do criador): ninguém recebe duas vezes."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    closing = models.ForeignKey(RecruiterClosing, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField("tipo", max_length=14, choices=CLOSING_LINE_KIND)
    tiktok_id = models.CharField("ID do criador (Backstage)", max_length=32, blank=True)
    username = models.CharField(max_length=120, blank=True)
    value = models.DecimalField("valor", max_digits=10, decimal_places=2, default=0)
    milestone_on = models.DateField("data do marco", null=True, blank=True)
    note = models.CharField("observação", max_length=300, blank=True)
    compensates_month = models.DateField("compensação do mês", null=True, blank=True,
                                         help_text="Preenchido nas linhas de compensação: o mês com OK que mudou depois.")

    class Meta:
        ordering = ["closing_id", "kind", "pk"]


# ------------------------------------------------------------------ fechamento das recrutadoras (etapa 3, 21/12/2026)
# Regras: HERA\creator-hub\Hera hub - area recrutamento\Regras_Fechamento_Recrutadoras_Hera.md. Cálculo em
# crm/closing.py; só as sócias e o sistema leem e gravam (web/migrations/0031). Sem CPF, RG ou endereço.
CONTRACT_KIND = [("mei", "MEI (nota fiscal)"), ("rpa", "Contribuinte individual (RPA)")]


class RecruiterContract(models.Model):
    """Contrato de remuneração de uma recrutadora (cadastrado pelas sócias em Configurações)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    recruiter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+", verbose_name="recrutadora")
    kind = models.CharField("vínculo", max_length=4, choices=CONTRACT_KIND)
    statement_name = models.CharField("nome no demonstrativo", max_length=160,
                                      help_text="Ex.: Fernanda Nascimento de Souza. Sem CPF, CNPJ, RG ou endereço.")
    contract_text = models.CharField("contrato (como aparece no demonstrativo)", max_length=300, blank=True,
                                     help_text="Ex.: Contrato de Prestação de Serviços de 05/08/2026 e Anexo I (Manual do Recrutador) v1.0")
    start_on = models.DateField("início para pagamento", help_text="No 1º mês, o fixo é proporcional a partir deste dia.")
    fixed = models.DecimalField("fixo mensal (R$)", max_digits=10, decimal_places=2, default=500)
    payment_terms = models.TextField("condições de pagamento (uma por linha)", blank=True,
                                     help_text="Saem no fim do demonstrativo. Ex.: Pagamento até o dia 20 do mês subsequente à apuração (cl. 5.2).")
    iss_withheld = models.BooleanField("reter ISS (só RPA)", default=False,
                                       help_text="Hoje desligado: a definir com a contabilidade.")
    iss_rate = models.DecimalField("ISS (%)", max_digits=5, decimal_places=2, default=3)
    other_inss_base = models.DecimalField("remuneração de outras fontes no mês (base do INSS já usada)", max_digits=10,
                                          decimal_places=2, default=0,
                                          help_text="Informada por ela, para respeitar o teto do INSS. Normalmente 0.")
    active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("agency", "recruiter")]
        verbose_name = "contrato de recrutadora"
        verbose_name_plural = "contratos das recrutadoras"

    def __str__(self):
        return self.statement_name


class CommissionRule(models.Model):
    """Regra das comissões, igual para as recrutadoras, com versão por mês de início. Uma versão nova pede o aditivo
    assinado (os contratos preveem aviso escrito; mudar regra sem aditivo não vale)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    valid_from = models.DateField("vale a partir do fechamento de (dia 1 do mês)")
    c1_free_until = models.PositiveSmallIntegerField("comissão 1: até qual posição não paga", default=14)
    c1_mid_until = models.PositiveSmallIntegerField("comissão 1: até qual posição paga o valor do meio", default=30)
    c1_mid_value = models.DecimalField("comissão 1: valor do meio (R$)", max_digits=8, decimal_places=2, default=3)
    c1_high_value = models.DecimalField("comissão 1: valor depois disso (R$)", max_digits=8, decimal_places=2, default=5)
    c2_value = models.DecimalField("comissão 2: criador qualificado (R$)", max_digits=8, decimal_places=2, default=10)
    c3_value = models.DecimalField("comissão 3: graduação (R$)", max_digits=8, decimal_places=2, default=50)
    c3_diamonds = models.PositiveIntegerField("comissão 3: diamantes dentro de um mês", default=80_000)
    c3_window_days = models.PositiveSmallIntegerField("comissão 3: janela desde a entrada (dias)", default=90)
    aditivo_signed = models.BooleanField("os aditivos com esta regra estão assinados", default=False)
    note = models.TextField("observação", blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("agency", "valid_from")]
        ordering = ["-valid_from"]
        verbose_name = "regra das comissões das recrutadoras"
        verbose_name_plural = "regras das comissões das recrutadoras"

    def __str__(self):
        return f"Regra desde {self.valid_from:%m/%Y}"


class TaxYear(models.Model):
    """Impostos do RPA num ano: INSS (alíquota e teto) e IRRF (tabela mensal e a redução da Lei 15.270/2025)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    year = models.PositiveSmallIntegerField("ano")
    inss_rate = models.DecimalField("INSS (%)", max_digits=5, decimal_places=2, default=11)
    inss_ceiling = models.DecimalField("teto do INSS (R$)", max_digits=10, decimal_places=2)
    irrf_brackets = models.JSONField("tabela mensal do IRRF", default=list,
                                     help_text="Lista de faixas [limite, alíquota, dedução]; na última, limite vazio (null). "
                                               "Ex.: [[2428.80, 0, 0], [2826.65, 0.075, 182.16], ..., [null, 0.275, 908.73]]")
    irrf_exempt_until = models.DecimalField("IRRF: isento até a base de (R$)", max_digits=10, decimal_places=2, default=5000)
    reduction_fixed = models.DecimalField("redução: valor fixo (R$)", max_digits=10, decimal_places=2, default=0)
    reduction_rate = models.DecimalField("redução: fator sobre a base", max_digits=9, decimal_places=6, default=0)
    reduction_until = models.DecimalField("redução: vale até a base de (R$)", max_digits=10, decimal_places=2, default=0)

    class Meta:
        unique_together = [("agency", "year")]
        ordering = ["-year"]
        verbose_name = "impostos do RPA (por ano)"
        verbose_name_plural = "impostos do RPA (por ano)"

    def __str__(self):
        return f"Impostos {self.year}"


ADJUSTMENT_KIND = [("valor", "Valor (R$)"), ("percentual", "Percentual sobre o subtotal (fixo + comissões)"),
                   ("ativo", "Comissão 2 manual (com o ID do criador)"), ("graduacao", "Comissão 3 manual (com o ID do criador)"),
                   # exclusões das sócias (21/12/2026): o criador sai daquela comissão só neste mês, com motivo
                   ("excluir_primeira_live", "Excluir da comissão 1 neste mês"), ("excluir_ativo", "Excluir da comissão 2 neste mês"),
                   ("excluir_graduacao", "Excluir da comissão 3 neste mês")]


class ClosingAdjustment(models.Model):
    """Ajuste das sócias num mês ainda sem o OK: bonificação, desconto, ou comissão 2 ou 3 lançada à mão (ex.: a
    transição de dezembro de 2026). Sempre com motivo; vai para o demonstrativo."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    recruiter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    month = models.DateField("mês (dia 1)")
    kind = models.CharField("tipo", max_length=24, choices=ADJUSTMENT_KIND)
    value = models.DecimalField("valor (R$)", max_digits=10, decimal_places=2, default=0)
    percent = models.DecimalField("percentual (%)", max_digits=6, decimal_places=2, default=0)
    tiktok_id = models.CharField("ID do criador (Backstage)", max_length=32, blank=True)
    username = models.CharField(max_length=120, blank=True)
    reason = models.CharField("motivo", max_length=300)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["month", "pk"]


class PaidBeforeApp(models.Model):
    """Comissão 2 ou 3 já paga fora do app, antes do primeiro fechamento calculado nele (decisão da Mariana de
    21/12/2026: os fechamentos antigos valem como foram pagos e não entram no app; esta lista só impede pagar de novo
    quem já recebeu). O ID do criador é achado na base de criadores pelo @."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    recruiter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+", verbose_name="recrutadora")
    kind = models.CharField("comissão", max_length=10, choices=[("ativo", "Comissão 2: criador ativo"),
                                                                 ("graduacao", "Comissão 3: graduação")])
    username = models.CharField("@ do criador", max_length=120)
    tiktok_id = models.CharField("ID do criador (Backstage)", max_length=32, blank=True,
                                 help_text="Deixe vazio: o app procura pelo @ na base de criadores.")
    paid_month = models.DateField("mês em que foi pago", null=True, blank=True)
    note = models.CharField("observação", max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "comissão já paga antes do app"
        verbose_name_plural = "comissões já pagas antes do app"
        ordering = ["recruiter_id", "kind", "username"]
        constraints = [models.UniqueConstraint(fields=["agency", "kind", "tiktok_id"], name="crm_ja_pago_unico")]

    def __str__(self):
        return f"{self.username} ({self.get_kind_display()})"


# ------------------------------------------------------------------ biblioteca das recrutadoras (etapa 5, 21/12/2026)
# Materiais da Hera para quem presta serviço de recrutamento: as sócias cadastram, as recrutadoras leem a versão
# vigente (aviso de versão nova). Confidenciais pelos contratos: sem link público e sem download. Regras em
# crm/library.py; RLS em web/migrations/0033.
class LibraryMaterial(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    title = models.CharField("título", max_length=160)
    description = models.CharField("descrição", max_length=300, blank=True)
    body = models.TextField("texto", help_text="Texto simples. Para formatar: # Título, ## Subtítulo, **negrito**, "
                                               "- item de lista, > mensagem (fica em destaque) e tabelas com | coluna | coluna |.")
    version = models.PositiveIntegerField("versão", default=1)
    version_date = models.DateField("data da versão", default=timezone.localdate)
    archived = models.BooleanField("arquivado", default=False, help_text="Arquivado some para as recrutadoras.")
    order = models.PositiveSmallIntegerField("ordem", default=0)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "title"]
        verbose_name = "material das recrutadoras"
        verbose_name_plural = "materiais das recrutadoras"

    def __str__(self):
        return self.title


class MaterialRead(models.Model):
    """Qual versão de cada material a recrutadora já abriu (para o aviso de versão nova)."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    material = models.ForeignKey(LibraryMaterial, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    version = models.PositiveIntegerField(default=1)
    read_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("material", "user")]
