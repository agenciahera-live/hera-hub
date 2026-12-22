from django.conf import settings
from django.db import models


class Agency(models.Model):
    """Agência dona dos dados. Todo dado de negócio pertence a uma agência (multi-agência, D1=B)."""

    name = models.CharField("nome", max_length=120)
    slug = models.SlugField(unique=True)
    timezone = models.CharField(max_length=64, default="America/Sao_Paulo")
    whatsapp_support = models.CharField("WhatsApp de suporte", max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "agência"

    def __str__(self):
        return self.name


class AgencySettings(models.Model):
    """Regras editáveis por agência (nada fixo no código)."""

    agency = models.OneToOneField(Agency, on_delete=models.CASCADE, related_name="settings")
    first_month_days = models.PositiveIntegerField("dias do grupo Primeiro Mês", default=30)
    onboarding_window_days = models.PositiveIntegerField("janela da meta de onboarding (dias)", default=14)
    onboarding_valid_days = models.PositiveIntegerField("dias válidos da meta de onboarding", default=5)
    onboarding_hours = models.PositiveIntegerField("horas da meta de onboarding", default=15)
    monthly_min_valid_days = models.PositiveIntegerField("dias válidos mínimos no mês", default=5)
    monthly_min_hours = models.PositiveIntegerField("horas mínimas no mês", default=15)
    free_exit_days = models.PositiveIntegerField("dias de saída livre", default=15)
    return_wait_days = models.PositiveIntegerField("carência para voltar (dias)", default=90)
    stale_data_days = models.PositiveIntegerField("alerta de importação atrasada após (dias sem importar)", default=2)
    auto_import_deadline_hour = models.PositiveSmallIntegerField(
        "leitura automática: avisar se não chegar até as (hora de Brasília)", default=10,
        help_text="Depois dessa hora, sem a leitura do dia, o painel pede o plano B (subir a planilha).")
    auto_import_max_exits = models.PositiveSmallIntegerField(
        "leitura automática: segurar para conferência com mais saídas que", default=5,
        help_text="Uma leitura com muitas saídas de uma vez não é gravada sozinha: fica esperando alguém conferir.")
    drop_alert_pct = models.PositiveIntegerField("alerta de queda maior que (%)", default=30)
    near_tier_pct = models.PositiveIntegerField("perto do próximo Tier a partir de (%)", default=85)
    no_live_alert_days = models.PositiveIntegerField("alerta sem LIVE após (dias)", default=7)
    no_live_steps = models.CharField("régua sem LIVE (dias, separados por vírgula)", max_length=40, default="4,14,21,30",
                                     help_text="Em cada um desses dias sem LIVE, o criador entra na fila com a mensagem da régua.")
    contact_limit_days = models.PositiveIntegerField("rodízio: dias sem mensagem individual (segunda a sábado)", default=4)
    daily_message_cap = models.PositiveIntegerField("teto de mensagens individuais por gestora por dia", default=30,
                                                    help_text="O que passa do teto fica para o dia seguinte, começando pelo rodízio.")
    restriction_escalate_days = models.PositiveIntegerField("restrição na conta: sobe para as sócias no dia", default=4)
    visit_suggestions_per_day = models.PositiveIntegerField("sugestões de visita por gestora por dia", default=3)
    pause_after_days = models.PositiveIntegerField("fase Pausa: dias sem LIVE", default=4,
                                                   help_text="Quem já fez LIVE e fica esse número de dias sem abrir entra na fase Pausa.")
    academy_all_open_level = models.PositiveSmallIntegerField(
        "Hera Academy: nível que abre todos os módulos", default=3,
        help_text="Quem chega a este nível (inclusive quem vem de outra agência) abre todos os módulos de uma vez. Cursos extras continuam só com liberação da gestão.")
    # Aulas de idiomas ao vivo (pedido de 30/11/2026): botões na Hera Academy para todos os criadores do app, desde o
    # primeiro acesso. Vazio = o botão não aparece.
    academy_english_group_url = models.URLField(
        "Hera Academy: link do grupo de Inglês (WhatsApp)", blank=True,
        help_text="Link de convite do grupo das aulas ao vivo de Inglês. Vazio = o botão não aparece no app.")
    academy_spanish_group_url = models.URLField(
        "Hera Academy: link do grupo de Espanhol (WhatsApp)", blank=True,
        help_text="Link de convite do grupo das aulas ao vivo de Espanhol. Vazio = o botão não aparece no app.")
    battle_notice_days = models.PositiveSmallIntegerField(
        "batalha oficial: antecedência mínima do pedido (dias)", default=7,
        help_text="O criador escolhe datas a partir de hoje + este número de dias. É o tempo de a Hera achar o oponente e os dois lados divulgarem.")
    graduation_diamonds = models.PositiveIntegerField("graduação: diamantes em um mês (regra do TikTok)", default=80_000)
    graduation_window_days = models.PositiveIntegerField("graduação: janela a partir da entrada (dias)", default=90,
                                                         help_text="Os 3 primeiros meses de casa. Cada mês com o mínimo de diamantes dentro da janela vale uma graduação.")
    anonymize_after_days = models.PositiveIntegerField("anonimizar dados após saída (dias)", default=180)
    access_code_days = models.PositiveIntegerField("validade do código de acesso ao app (dias)", default=7)
    # Carteira automática (decisão da Mariana de 01/12/2026): criador novo entra direto na carteira desta gestora.
    default_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="gestora padrão dos criadores novos",
        help_text="Todo criador novo que a leitura do Backstage trouxer entra direto na carteira desta gestora, menos os "
                  "dos grupos parceiros marcados com \"fica fora da carteira automática\". Ela também pode passar um "
                  "criador da carteira dela para outra gestora, na ficha. Vazio = ninguém entra sozinho em carteira.")
    whatsapp_api_trigger = models.PositiveIntegerField(
        "gatilho para testar API do WhatsApp (mensagens em lote/semana)", null=True, blank=True
    )
    community_brand_posts_per_month = models.PositiveIntegerField(default=1)
    # Teste do app com poucos criadores (etapa 3, passo 3.7): datas e a trava do código de acesso
    app_test_start = models.DateField("teste do app: início", null=True, blank=True)
    app_test_end = models.DateField("teste do app: fim", null=True, blank=True)
    app_test_only_testers = models.BooleanField(
        "teste do app: só quem participa recebe código de acesso", default=False,
        help_text="Ligado, a gestão só consegue gerar código de acesso para os criadores marcados no teste.")
    # Indique e ganhe (passo 4.7; regulamento de novembro de 2026). As faixas de cada mês ficam em "Faixas do Indique e ganhe".
    referral_referrer_min_hours = models.PositiveSmallIntegerField(
        "Indique e ganhe: horas de LIVE de quem indicou no mês", default=25,
        help_text="Para receber o bônus de um mês, quem indicou precisa ter feito estas horas e os dias válidos abaixo naquele mês.")
    referral_referrer_min_days = models.PositiveSmallIntegerField("Indique e ganhe: dias válidos de quem indicou no mês", default=8)
    referral_entry_cutoff_day = models.PositiveSmallIntegerField(
        "Indique e ganhe: entrada até o dia (Mês 1 = mês da entrada)", default=15,
        help_text="Se a pessoa indicada entrar depois deste dia, o Mês 1 passa a ser o mês seguinte.")
    referral_m2_min_diamonds = models.PositiveIntegerField("Indique e ganhe: diamantes mínimos no Mês 2", default=10_000)
    referral_m3_min_diamonds = models.PositiveIntegerField("Indique e ganhe: diamantes mínimos no Mês 3", default=25_000)
    legal_name = models.CharField("razão social (recibos)", max_length=160, blank=True, default="HERA AGÊNCIA E MARKETING DIGITAL")
    cnpj = models.CharField("CNPJ (recibos)", max_length=20, blank=True)
    referral_graduation_bonus = models.DecimalField(
        "Indique e ganhe: bônus único de graduação (R$)", max_digits=8, decimal_places=2, default=50,
        help_text="A pessoa indicada graduou (a mesma regra da graduação acima).")
    # Conquistas e prêmios (passo 5.3; plano da Mariana de 26/11/2026). Os números dos níveis ficam nos Tiers.
    achievements_launch = models.DateField(
        "conquistas: data da estreia", null=True, blank=True,
        help_text="Vazia = as conquistas ainda não são calculadas. O que foi conquistado antes desta data aparece na tela "
                  "sem aviso no sininho e sem item na fila; quem entrou antes do app recebe níveis e tempo de casa com o "
                  "selo \"antes do app\".")
    achievements_best_month = models.CharField(
        "conquistas: marcos de Melhor mês (diamantes em um mês, separados por vírgula)", max_length=120,
        default="250000,500000,750000,1000000,2000000,3000000")
    achievements_merge_levels = models.BooleanField(
        "conquistas: juntar marco de Melhor mês que coincide com o início de um nível", default=True,
        help_text="Ligado, um marco igual ao início de um nível (ex.: 250 mil e o Nível 5; 80 mil num mês e o Nível 3) "
                  "vira uma conquista só, a do nível. Decisão da Mariana de 29/11/2026: ligado.")
    achievements_referrals = models.CharField(
        "conquistas: marcos de Indicações (indicações válidas na soma, separados por vírgula)", max_length=60,
        default="5,10,20,50,100")
    achievements_plaque_marks = models.CharField(
        "conquistas: marcos de Melhor mês que dão placa (diamantes, separados por vírgula)", max_length=120,
        default="250000,500000,1000000,3000000",
        help_text="Plano de 26/11/2026. Marco que juntou com o início de um nível dá a placa na conquista do nível.")
    achievements_referral_prizes = models.CharField(
        "conquistas: prêmio em Pix por marco de Indicações (marco:valor em R$, separados por vírgula)", max_length=120,
        blank=True, help_text="Ex.: 10:100,20:50,50:50,100:50. Vazio = a trilha Indicações não gera prêmio. Os valores são "
                              "decididos pelas sócias e vêm além do que o regulamento do Indique e ganhe já paga.")
    # Leads de recrutamento (pedido de 16/12/2026; regras em crm/leads.py). Lead parado fica livre para outra recrutadora.
    lead_new_days = models.PositiveSmallIntegerField(
        "leads: dias que um lead “Novo” fica protegido", default=7,
        help_text="Depois disso, sem atividade da recrutadora, o lead fica livre para outra recrutadora assumir.")
    lead_active_days = models.PositiveSmallIntegerField(
        "leads: dias sem atividade até o lead em andamento ficar livre", default=15,
        help_text="Vale para Em conversa, Não respondeu, Live teste agendada e Fez live teste. Atividade = mudar o status, "
                  "escrever uma observação ou marcar o próximo contato.")
    lead_no_interest_days = models.PositiveSmallIntegerField(
        "leads: dias até um lead “Sem interesse” ficar livre", default=60)
    lead_next_contact_max_days = models.PositiveSmallIntegerField(
        "leads: próximo contato no máximo a quantos dias", default=30,
        help_text="Um próximo contato marcado protege o lead até a data dele, até este limite.")
    lead_warn_days = models.PositiveSmallIntegerField(
        "leads: avisar a recrutadora quando faltarem (dias) para o lead ficar livre", default=3)
    # decisões da Mariana de 21/12/2026: lista leve para as recrutadoras e limpeza dos dados pessoais
    lead_free_visible_days = models.PositiveSmallIntegerField(
        "leads: dias que um lead livre fica na lista das recrutadoras", default=30,
        help_text="Depois disso, o lead sai de Leads livres e de Meus leads e vai para o Arquivo (só as sócias veem). "
                  "Ele não some: o @ continua conferido no cadastro e a rotina ainda pode reabrir.")
    # referências da performance das recrutadoras (etapa 4, 21/12/2026; Anexo I e decisões da Mariana)
    perf_leads_week_ref = models.PositiveSmallIntegerField("performance: leads registrados por semana (referência)", default=70)
    perf_conversion_ref = models.PositiveSmallIntegerField("performance: conversão de lead em recruta (%)", default=30)
    perf_conversion_window_days = models.PositiveSmallIntegerField(
        "performance: dias para o lead virar recruta (conversão)", default=30,
        help_text="Conta os leads com atendimento iniciado no período que entraram na agência até este número de dias depois.")
    perf_first_live_3d_ref = models.PositiveSmallIntegerField("performance: 1ª LIVE em até 3 dias da entrada (%)", default=50)
    perf_qualified_ref = models.PositiveSmallIntegerField("performance: qualificados em 14 dias (%)", default=30)
    perf_retention_min_valid_days = models.PositiveSmallIntegerField(
        "performance: dias válidos no mês seguinte para contar como retido", default=1)
    lead_anonymize_after_days = models.PositiveSmallIntegerField(
        "leads: apagar telefone e observações depois de (dias) parado", default=365,
        help_text="Lead que não virou criador e ficou parado este tempo perde o telefone, as observações, o nome e os "
                  "textos da conversa. Ficam o @, o canal, as datas e o status, para os números e para não abordar duas vezes.")

    class Meta:
        verbose_name = "configurações da agência"
        verbose_name_plural = "configurações da agência"

    def __str__(self):
        return f"Configurações · {self.agency}"


class PartnerGroup(models.Model):
    """Grupo/rede parceira (coluna 'Grupo' do Backstage). 'Não está em um grupo' = Hera direta."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="partner_groups")
    name = models.CharField("nome no Backstage", max_length=120)
    is_direct = models.BooleanField("é a própria agência (sem grupo)", default=False)
    streamer_access_enabled = models.BooleanField("streamers deste grupo acessam o app", default=False)
    outside_auto_portfolio = models.BooleanField(
        "fica fora da carteira automática", default=False,
        help_text="Marcado, os criadores novos deste grupo não entram sozinhos na carteira da gestora padrão "
                  "(Configurações da agência). Decisão de 01/12/2026: Lunow e Impulse ficam fora.")
    partner_sees_agency_campaigns = models.BooleanField(
        "a gestora parceira vê as Campanhas da Agência", default=False,
        help_text="Marcado, a gestora parceira deste grupo vê na tela Campanhas as Campanhas da Agência (as internas da "
                  "Hera, lidas do Backstage), só para ler, como as do TikTok. Pedido da Mariana de 22/12/2026.")

    class Meta:
        unique_together = [("agency", "name")]
        verbose_name = "grupo parceiro"
        verbose_name_plural = "grupos parceiros"

    def __str__(self):
        return self.name


class PartnerBrand(models.Model):
    """Logo e cor principal do app para os criadores de um grupo parceiro (03/12/2026; regras em core/branding.py).

    Quem muda: a gestora parceira do grupo ou uma sócia (também no banco: web/migrations/0026). O logo fica no banco,
    e não em arquivo, porque o Railway apaga os arquivos enviados a cada versão nova."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="partner_brands")
    partner_group = models.OneToOneField(PartnerGroup, on_delete=models.CASCADE, related_name="brand")
    logo = models.BinaryField("logo (PNG reduzido)", null=True, blank=True, editable=False)
    logo_updated_at = models.DateTimeField(null=True, blank=True)
    color = models.CharField("cor principal", max_length=20, blank=True, default="")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "marca do grupo parceiro"
        verbose_name_plural = "marcas dos grupos parceiros"

    def __str__(self):
        return f"Marca · {self.partner_group}"

    @property
    def has_logo(self):
        if hasattr(self, "_has_logo"):  # anotado em core.branding.brand_for, que não carrega a imagem a cada tela
            return self._has_logo
        return bool(self.logo)

    @property
    def logo_version(self):
        return int(self.logo_updated_at.timestamp()) if self.logo_updated_at else 0

    @property
    def css_vars(self):
        """Variáveis de cor do tema que a cor escolhida troca (só cores da paleta; vazio = cor da Hera)."""
        from .branding import color_vars

        return color_vars(self.color)


class Role(models.TextChoices):
    ADMIN = "admin", "Admin/CEO"
    GESTORA = "gestora", "Gestora de creators"
    RECRUTADORA = "recrutadora", "Recrutadora"
    CONTEUDO = "conteudo", "Conteúdo"
    FINANCEIRO = "financeiro", "Financeiro"
    ANALISTA = "analista", "Analista (somente leitura)"
    GESTOR_PARCEIRA = "gestor_parceira", "Gestora parceira (Lunow, Impulse)"  # etapa 6: escolha o grupo no papel
    STREAMER = "streamer", "Streamer"


STAFF_ROLES = {Role.ADMIN, Role.GESTORA, Role.RECRUTADORA, Role.CONTEUDO, Role.FINANCEIRO, Role.ANALISTA, Role.GESTOR_PARCEIRA}


class Membership(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    partner_group = models.ForeignKey(PartnerGroup, null=True, blank=True, on_delete=models.SET_NULL)
    phone = models.CharField("WhatsApp", max_length=30, blank=True)
    active = models.BooleanField(default=True)
    # Só no papel Gestora: quem recebe os itens que não podem esperar quando ela avisa "Hoje não trabalho".
    # Vazio = as sócias. Definido pelas sócias na tela Carteiras (uma sócia; até 16/12/2026 podia ser também uma recrutadora).
    covered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                   verbose_name="quem cobre quando não trabalha")
    # Só no papel Recrutadora (leads, 16/12/2026): o nome curto que a rotina dos leads usa para mandar o lead para ela.
    lead_code = models.SlugField(
        "identificador nos leads", max_length=40, blank=True,
        help_text="Só para o papel Recrutadora: o nome curto, sem espaço nem acento, que a rotina dos leads usa para "
                  "mandar o lead para ela (ex.: adrielly).")

    class Meta:
        unique_together = [("user", "agency", "role")]
        verbose_name = "papel"
        verbose_name_plural = "papéis"

    def __str__(self):
        return f"{self.user} · {self.get_role_display()}"


class Consent(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consents")
    version = models.CharField(max_length=20)
    accepted_at = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        unique_together = [("user", "version")]


class AuditLog(models.Model):
    """Log de ações administrativas (LGPD)."""

    agency = models.ForeignKey(Agency, null=True, blank=True, on_delete=models.SET_NULL)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=200, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-at"]


class AppEvent(models.Model):
    """Eventos de uso (ex.: app_open) para medir streamers ativos por semana."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    event = models.CharField(max_length=40)
    at = models.DateTimeField(auto_now_add=True, db_index=True)


class Outbox(models.Model):
    """Fila de envios futuros (WhatsApp API, e-mail, push). No MVP só registra; o envio é ligado na V2."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    channel = models.CharField(max_length=20, choices=[("whatsapp", "WhatsApp"), ("email", "E-mail"), ("push", "Push")])
    to = models.CharField(max_length=200)
    template_code = models.CharField(max_length=40, blank=True)
    body = models.TextField()
    status = models.CharField(max_length=20, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
