from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import Agency, PartnerGroup
from crm.models import Creator

User = settings.AUTH_USER_MODEL


class AudienceMixin(models.Model):
    """Público por grupo de comunidade, Tier e parceira. Vazio = todos."""

    audience_groups = models.JSONField("grupos (vazio = todos)", default=list, blank=True)
    audience_tiers = models.JSONField("Tiers (vazio = todos)", default=list, blank=True)
    audience_partners = models.ManyToManyField(PartnerGroup, blank=True, related_name="+")
    only_first_month = models.BooleanField("só novatos (Primeiro Mês)", default=False)

    class Meta:
        abstract = True


class Campaign(AudienceMixin):
    SOURCES = [("backstage", "Oficial (Backstage)"), ("interna", "Interna"), ("relampago", "Relâmpago"), ("pontos", "Pontos (V2)")]
    METRICS = [
        ("diamonds", "Diamantes"),
        ("hours", "Horas de LIVE"),
        ("valid_days", "Dias válidos"),
        ("battles", "Batalhas"),
        ("new_followers", "Novos seguidores"),
    ]
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="campaigns")
    name = models.CharField("nome", max_length=120)
    source = models.CharField("origem", max_length=20, choices=SOURCES, default="backstage")
    banner = models.ImageField(upload_to="campanhas/", blank=True)
    featured = models.BooleanField("destaque do mês", default=False,
                                   help_text="Campanhas oficiais em destaque aparecem para o streamer. Não precisa cadastrar todas as do TikTok.")
    what_to_do = models.TextField("o que o streamer deve fazer (resumo)", blank=True,
                                  help_text="2 a 4 linhas simples. Ex.: faça 15 dias válidos e 40h até 30/09; batalhas contam em dobro no fim de semana.")
    tiktok_url = models.URLField("link da campanha no TikTok", blank=True,
                                 help_text="Copie o link da campanha no Backstage/TikTok. O card da campanha abre este link.")
    rules = models.TextField("regras")
    prizes = models.TextField("prêmios", blank=True)
    start = models.DateField("início")
    end = models.DateField("fim")
    metric = models.CharField("métrica acompanhada", max_length=20, choices=METRICS, default="diamonds")
    goal = models.DecimalField("alvo da campanha (opcional)", max_digits=12, decimal_places=2, null=True, blank=True)
    estimated_cost = models.DecimalField("custo estimado (R$)", max_digits=10, decimal_places=2, null=True, blank=True)
    published = models.BooleanField(default=True)

    # Leitura de campanhas do Backstage (passo 3.4; regras em engage/campaigns.py). O Claude lê a tela Campanhas e envia
    # pela porta de importação; ninguém cadastra campanha do TikTok à mão. A gestão escolhe o foco ("featured").
    # As da aba "Campanhas dirigidas pela Agência" são as Campanhas da Agência (internas da Hera): entram com foco
    # ligado (decisão da Mariana de 22/12/2026) e aparecem no app como "Campanha da Hera" (`is_hera`).
    TABS = [("plataforma", "Campanha da plataforma"), ("agencia", "Campanha da Agência")]
    KINDS_TIKTOK = [("tabela", "Tabela de classificação"), ("batalha", "Desafio de batalha"), ("missao", "Missão")]
    MECHANICS = [("batalha", "Batalha"), ("horas", "Horas e constância"), ("fa_clube", "Fã-clube"), ("presentes", "Presentes e galeria"),
                 ("cohost", "Convidados e co-host"), ("videos", "Vídeos")]
    backstage_key = models.CharField("identificação no Backstage", max_length=160, blank=True, db_index=True,
                                     help_text="Preenchida pela leitura: o ID da campanha ou, sem ID, o nome com a data de início.")
    backstage_tab = models.CharField("aba do Backstage", max_length=12, choices=TABS, blank=True)
    tiktok_kind = models.CharField("tipo no TikTok", max_length=12, choices=KINDS_TIKTOK, blank=True)
    recommended_level = models.CharField("nível recomendado", max_length=60, blank=True)
    mechanic = models.CharField("mecânica principal", max_length=12, choices=MECHANICS, blank=True,
                                help_text="Uma só. O Claude propõe ao ler as regras; a gestão confere.")
    prize_until = models.PositiveSmallIntegerField("premia até a posição", null=True, blank=True)
    participants_n = models.PositiveIntegerField("participantes (leitura)", null=True, blank=True)
    eligible_n = models.PositiveIntegerField("elegíveis (leitura)", null=True, blank=True)
    total_diamonds = models.BigIntegerField("total de diamantes (leitura)", null=True, blank=True)
    do_not_offer = models.BooleanField("não oferecer", default=False,
                                       help_text="O prêmio não compensa ou não combina com a Hera: some do app e da sugestão para todos.")
    read_at = models.DateTimeField("última leitura", null=True, blank=True)
    # Campanha da Agência liberada, uma por uma, para a gestora parceira do grupo (só para ler). Decisão da Mariana de
    # 22/12/2026: a sócia libera na tela Campanhas; sem liberação, a gestora parceira não vê a campanha.
    partner_viewers = models.ManyToManyField(PartnerGroup, blank=True, related_name="released_campaigns",
                                             verbose_name="liberada para a gestora parceira de")

    # Avaliação da campanha nova (passo 4.5, decisão da Mariana de 22/11/2026; ampliada em 23/11, 2-A): campanha nova da
    # plataforma lida do Backstage chega "aguardando" e só aparece (app, ficha, fila, sugestão) depois que alguém confere a
    # mecânica, até que posição premia, os prêmios e o nível recomendado e aprova. Desde 23/11 decide a gestora (no
    # Dashboard, na leitura da manhã) ou uma sócia (no Painel), quem avaliar primeiro; `approved_by` guarda quem foi e as
    # sócias podem reabrir. As dirigidas pela Agência e as antigas não passam por aqui ("").
    APPROVALS = [("", "Não precisa"), ("aguardando", "Aguardando avaliação"), ("aprovada", "Aprovada"),
                 ("recusada", "Não oferecer")]
    approval = models.CharField("avaliação da campanha nova", max_length=12, choices=APPROVALS, blank=True, default="")
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-start"]
        verbose_name = "campanha"

    @property
    def waiting_approval(self):
        return self.approval == "aguardando"

    @property
    def blocked(self):
        """Ainda não avaliada, ou avaliada como "não oferecer": não aparece em lugar nenhum fora da gestão."""
        return self.approval in ("aguardando", "recusada")

    def __str__(self):
        return self.name

    @property
    def is_hera(self):
        """Campanha da Hera: lida da aba "Campanhas dirigidas pela Agência" do Backstage ou cadastrada no app (interna,
        relâmpago). As outras do Backstage são do TikTok. O criador vê essa classificação em cada card (22/12/2026)."""
        return self.backstage_tab == "agencia" or self.source != "backstage"

    @property
    def origin_label(self):
        return "Campanha da Hera" if self.is_hera else "Campanha do TikTok"

    @property
    def tracked_in_app(self):
        """Campanhas do Backstage são acompanhadas no próprio TikTok (tempo real). O app só acompanha o progresso das internas."""
        return self.source != "backstage"

    def is_active(self, today=None):
        today = today or timezone.localdate()
        return self.published and self.start <= today <= self.end


class CampaignParticipant(models.Model):
    """Quem participa de uma campanha. Duas origens:
    - manual (ex.: 'Primeira Conquista', 'Volta por Cima'): a gestão inclui; `status` vazio;
    - leitura do Backstage: a situação do criador na campanha (qualifica-se, inscrito, em andamento, encerrada).
    Se a campanha não tiver nenhuma linha, vale o público (Tiers, grupos, Primeiro Mês)."""

    STATUSES = [("qualifica", "Qualifica-se"), ("inscrito", "Inscrito"), ("andamento", "Em andamento"), ("encerrada", "Encerrada")]
    ACTIVE = ("", "qualifica", "inscrito", "andamento")  # o que conta como "participa" no app (vazio = inclusão manual)

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="participants")
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="campaign_entries")
    status = models.CharField("situação no Backstage", max_length=12, choices=STATUSES, blank=True)
    from_backstage = models.BooleanField("veio da leitura", default=False)
    added_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("campaign", "creator")]


class CampaignPosition(models.Model):
    """Posição do criador na tabela de classificação de uma campanha, pela leitura diária (passo 4.5, decisão da
    Mariana de 22/11/2026: a gestora vê a posição de cada criador, uma frase por criador, nunca uma tabela ordenada).

    Só a gestão lê (RLS em web/migrations/0013); o criador nunca: no app dele não existe posição nem ranking.
    Só a leitura (sistema) grava. `prev_position` = a posição do dia anterior de leitura, para "pode perder posição"."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="positions")
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="campaign_positions")
    position = models.PositiveIntegerField("posição")
    points = models.BigIntegerField("pontos", null=True, blank=True)
    to_next = models.BigIntegerField("pontos para subir uma posição", null=True, blank=True)
    prev_position = models.PositiveIntegerField("posição na leitura do dia anterior", null=True, blank=True)
    read_at = models.DateTimeField("leitura")

    class Meta:
        unique_together = [("campaign", "creator")]


class CampaignPick(models.Model):
    """Campanha do momento escolhida pela gestora na ficha (vence a sugestão automática). `campaign` vazio = sem campanha
    do momento para este criador."""

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="campaign_pick")
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    picked_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    picked_at = models.DateTimeField(default=timezone.now)


class PointsLedger(models.Model):
    """Extrato de pontos (tela na V2)."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE)
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE)
    points = models.IntegerField()
    reason = models.CharField(max_length=200)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)


class Announcement(AudienceMixin):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    title = models.CharField("título", max_length=140)
    body = models.TextField("texto")
    link = models.URLField(blank=True)
    pinned = models.BooleanField("fixar no topo", default=False)
    publish_at = models.DateTimeField("publicar em", default=timezone.now)
    expires_at = models.DateTimeField("expira em", null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    notified = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["-pinned", "-publish_at"]
        verbose_name = "aviso"

    def __str__(self):
        return self.title


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=30)
    title = models.CharField(max_length=160)
    body = models.TextField(blank=True)
    url = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Course(AudienceMixin):
    """Módulo da Hera Academy (a página educacional da visão). Abre por nível e por marco, nunca pelo tempo de casa
    sozinho (regras em engage/academy.py)."""

    OPENS = [
        ("acesso", "No primeiro acesso"),
        ("primeira_live", "Depois da 1ª LIVE"),
        ("dia15", "Ao fechar os 14 dias, ou no D15"),
        ("nivel", "Ao chegar a um nível"),
        ("gestao", "Só com liberação da gestão (cursos extras)"),
    ]

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    title = models.CharField("título", max_length=140)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    published = models.BooleanField(default=True)
    opens_on = models.CharField("quando abre", max_length=20, choices=OPENS, default="acesso")
    opens_level = models.PositiveSmallIntegerField("nível que abre", null=True, blank=True,
                                                   help_text="Só para \"Ao chegar a um nível\". Ex.: 3 abre no Nível 3.")

    class Meta:
        ordering = ["order"]
        verbose_name = "módulo da Hera Academy"
        verbose_name_plural = "módulos da Hera Academy"

    def __str__(self):
        return self.title


class Lesson(models.Model):
    TOPICS = [
        ("", "—"),
        ("rotina", "Rotina e dias de LIVE"),
        ("interacao", "Interação"),
        ("batalhas", "Batalhas e co-host"),
        ("fa_clube", "Fã-clube"),
    ]

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="lessons")
    title = models.CharField(max_length=140)
    video_url = models.URLField("link do vídeo")
    minutes = models.PositiveSmallIntegerField(default=5)
    about_battles = models.BooleanField("explica a batalha oficial", default=False,
                                        help_text="Marque na aula que explica o que é uma batalha oficial. Ela ganha um botão na tela Pedir batalha.")
    topic = models.CharField("ponto que a aula ajuda", max_length=20, choices=TOPICS, blank=True,
                             help_text="Quando esse ponto cai no mês do criador, o app recomenda esta aula.")
    order = models.PositiveSmallIntegerField(default=0)
    # Vídeo do YouTube que não toca dentro do app (incorporação desligada, vídeo privado ou removido): o player do
    # criador avisa e a gestão vê o aviso (pedido de 01/12/2026). Some sozinho quando o vídeo volta a tocar ou o link muda.
    embed_error_at = models.DateTimeField("vídeo não toca no app desde", null=True, blank=True, editable=False)
    embed_error_code = models.PositiveSmallIntegerField("código do erro do YouTube", null=True, blank=True, editable=False)

    class Meta:
        ordering = ["order"]
        verbose_name = "aula"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if self.pk and self.embed_error_at:
            old = type(self).objects.filter(pk=self.pk).values_list("video_url", flat=True).first()
            if old is not None and old != self.video_url:  # link novo: o aviso antigo deixa de valer
                self.embed_error_at = self.embed_error_code = None
        super().save(*args, **kwargs)


class ExtraReleaseBatch(models.Model):
    """Curso extra liberado para vários criadores de uma vez (passo 5.4; decisão 3A da Mariana de 23/11/2026), pelos
    filtros nível, grupo, trilha e nicho. Guarda quem liberou, os filtros e quantos receberam; o lote pode ser
    desfeito (apaga as liberações dele; as aulas assistidas ficam). Regras em engage/extra_courses.py."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE, related_name="+")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="batches")
    filters = models.JSONField("filtros", default=dict, blank=True)
    description = models.CharField("filtros (texto)", max_length=240, blank=True)
    count = models.PositiveIntegerField("criadores que receberam", default=0)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    undone_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    undone_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class ModuleRelease(models.Model):
    """Módulo liberado antes da hora pela gestão para um criador (ou curso extra liberado)."""

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="module_releases")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="releases")
    batch = models.ForeignKey(ExtraReleaseBatch, null=True, blank=True, on_delete=models.SET_NULL, related_name="releases",
                              help_text="Liberação em lote de curso extra (passo 5.4); vazio = liberado na ficha.")
    released_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    released_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("creator", "course")]


class LessonPick(models.Model):
    """A aula que a gestora escolheu na ficha. Vence a sugestão automática da aula recomendada."""

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="lesson_pick")
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="+")
    picked_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    picked_at = models.DateTimeField(default=timezone.now)


class LessonProgress(models.Model):
    """Aula concluída. Continua sendo a única fonte de "concluída" (fila, Painel das sócias, próxima aula)."""

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE)
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="lesson_progress")
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("lesson", "creator")]


class LessonStart(models.Model):
    """O criador começou a aula (pedido de 01/12/2026): primeiro play no vídeo do YouTube dentro do app ou, para link
    de outro lugar, o toque em "Assistir a aula". Com LessonStart e sem LessonProgress, a aula está "incompleta".
    Regras em engage/lesson_progress.py."""

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="+")
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="lesson_starts")
    started_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("lesson", "creator")]


class Tip(AudienceMixin):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    text = models.TextField()
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.text[:60]


class MessageTemplate(models.Model):
    """Biblioteca de mensagens: scripts do Playbook com variáveis {nome}, {dias_validos} etc.

    O mesmo código pode ter variações por trilha e por "faz batalha" (campo `variant`). Quem escolhe a variação
    certa para cada criador é engage.services.template_for. Toda mudança de texto guarda a versão anterior
    (MessageVersion) e passa pelo verificador de tom (engage/tom.py)."""

    SOURCES = [("playbook", "Playbook"), ("roteiro", "Roteiro online"), ("provisorio", "Provisório: sem texto no Playbook"),
               ("agencia", "Criado pela agência")]
    BATTLES = [("", "Tanto faz"), ("sim", "Faz ou topa batalha"), ("nao", "Não faz batalha")]

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    code = models.CharField("código", max_length=30)
    variant = models.CharField("variação", max_length=40, blank=True, help_text="Vazio = modelo geral. Ex.: outra-agencia, sem-batalha.")
    stage = models.CharField("etapa", max_length=80)
    title = models.CharField("título", max_length=140)
    body = models.TextField("mensagem")
    tracks = models.JSONField("trilhas (vazio = todas)", default=list, blank=True)
    battles = models.CharField("faz batalha", max_length=3, choices=BATTLES, blank=True)
    source = models.CharField("origem", max_length=12, choices=SOURCES, default="agencia")
    marketing = models.BooleanField("categoria marketing (sem uso)", default=False)
    order = models.PositiveSmallIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "id"]
        unique_together = [("agency", "code", "variant")]
        verbose_name = "modelo de mensagem"
        verbose_name_plural = "modelos de mensagem"

    def __str__(self):
        return f"{self.code}{'/' + self.variant if self.variant else ''} · {self.title}"

    @property
    def provisional(self):
        return self.source == "provisorio"

    @property
    def tone_problems(self):
        from .tom import verificar_tom_mensagem

        return verificar_tom_mensagem(self.body)

    @property
    def variables(self):
        import re

        return sorted(set(re.findall(r"\{(\w+)\}", self.body)))

    def clean(self):
        """Verificador de tom: vale para a tela Mensagens e para o painel de cadastros."""
        from django.core.exceptions import ValidationError

        problems = self.tone_problems
        if problems:
            raise ValidationError({"body": "O verificador de tom barrou esta mensagem: " + "; ".join(problems) + "."})


class MessageVersion(models.Model):
    """Versão anterior de um modelo de mensagem, guardada a cada mudança de texto ou de título. Nada é sobrescrito."""

    template = models.ForeignKey(MessageTemplate, on_delete=models.CASCADE, related_name="versions")
    title = models.CharField(max_length=140)
    body = models.TextField()
    saved_at = models.DateTimeField("valeu até", default=timezone.now)
    saved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                 help_text="Quem fez a mudança que aposentou esta versão.")

    class Meta:
        ordering = ["-saved_at", "-id"]
        verbose_name = "versão anterior de mensagem"


class FaqItem(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    category = models.CharField("categoria", max_length=60)
    question = models.CharField("pergunta", max_length=240)
    answer = models.TextField("resposta", help_text="Pode usar {nome}, {dias_validos_mes}, {horas_mes}, {falta_dias_min}, {falta_horas_min}, {tier}")
    keywords = models.CharField("sinônimos/palavras-chave", max_length=400, blank=True, help_text="separados por vírgula, ex.: pk, batalha")
    lesson = models.ForeignKey(Lesson, null=True, blank=True, on_delete=models.SET_NULL)
    active = models.BooleanField(default=True)
    helpful = models.PositiveIntegerField(default=0, editable=False)
    not_helpful = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        verbose_name = "pergunta (Q&A)"
        verbose_name_plural = "perguntas (Q&A)"

    def __str__(self):
        return self.question


class FaqSearch(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    query = models.CharField(max_length=240)
    results = models.PositiveSmallIntegerField()
    at = models.DateTimeField(auto_now_add=True)


class SupportTicket(models.Model):
    """O que o criador manda pela tela Ajuda (passo 3.5). Entra na fila do dia, no bloco de suporte.
    O aviso de restrição ou banimento também abre o caso da conta (crm/account_report.py)."""

    KINDS = [("duvida", "Dúvida"), ("conversa", "Pedido de conversa"), ("restricao", "Aviso de restrição ou banimento"),
             ("saida", "Quer conversar sobre sair")]
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="tickets")
    kind = models.CharField("tipo", max_length=12, choices=KINDS, default="duvida")
    question = models.TextField()
    status = models.CharField(max_length=20, default="aberto", choices=[("aberto", "Aberto"), ("respondido", "Respondido")])
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)


class PartnerOffer(AudienceMixin):
    CATEGORIES = [
        ("iluminacao", "Iluminação"), ("som", "Som"), ("cadeira", "Cadeira"), ("celular", "Celular e acessórios"),
        ("cursos", "Cursos"), ("servicos", "Serviços"), ("outros", "Outros"),
    ]
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    brand = models.CharField("marca", max_length=80)
    title = models.CharField("oferta", max_length=140)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    coupon = models.CharField("cupom", max_length=60, blank=True)
    url = models.URLField("link", blank=True)
    affiliate = models.BooleanField("link gera comissão para a Hera", default=False)
    recommended_for = models.CharField("kit recomendado para", max_length=60, blank=True, help_text="ex.: Tier 1–2")
    valid_until = models.DateField("válido até", null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "benefício"

    def __str__(self):
        return f"{self.brand} · {self.title}"


class OfferClick(models.Model):
    offer = models.ForeignKey(PartnerOffer, on_delete=models.CASCADE, related_name="clicks")
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    used_coupon = models.BooleanField(default=False)
    at = models.DateTimeField(auto_now_add=True)


class Survey(AudienceMixin):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    title = models.CharField(max_length=140)
    intro = models.CharField(max_length=240, blank=True)
    anonymous = models.BooleanField("respostas anônimas", default=False)
    only_app_testers = models.BooleanField("só para quem participa do teste do app", default=False)
    opens_at = models.DateTimeField(default=timezone.now)
    closes_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "pesquisa"

    def __str__(self):
        return self.title

    def is_open(self):
        now = timezone.now()
        return self.opens_at <= now and (self.closes_at is None or now <= self.closes_at)


class SurveyQuestion(models.Model):
    KINDS = [("nps", "Nota 0–10"), ("single", "Escolha única"), ("multi", "Múltipla escolha"), ("text", "Texto curto")]
    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField(max_length=240)
    kind = models.CharField(max_length=10, choices=KINDS)
    options = models.JSONField(default=list, blank=True, help_text='["opção 1", "opção 2"]')
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]


class SurveyCompletion(models.Model):
    """Quem já respondeu (separado das respostas, para permitir anonimato)."""

    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name="completions")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("survey", "user")]


class SurveyAnswer(models.Model):
    question = models.ForeignKey(SurveyQuestion, on_delete=models.CASCADE, related_name="answers")
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)  # vazio se anônima
    value = models.TextField()
    at = models.DateTimeField(auto_now_add=True)


class CommunityProfile(models.Model):
    """Cartão público do streamer dentro da agência (@ do TikTok é público).
    Usado no convite de batalha e, na V2, na Comunidade. Sem dados sensíveis, por isso fora do RLS."""

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="community")
    public_name = models.CharField(max_length=80)
    username = models.CharField(max_length=120)
    tier = models.PositiveSmallIntegerField(default=1)
    accepts_battles = models.BooleanField("aceita convites de batalha", default=True)
    about = models.TextField("sobre mim", blank=True)
    brand_link = models.URLField("link da minha marca", blank=True)

    def __str__(self):
        return f"@{self.username}"


class CampaignStanding(models.Model):
    """Progresso de cada participante, calculado após cada importação. Sem posição: não existe ranking no app."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="standings")
    creator_id_ref = models.BigIntegerField(db_index=True)
    username = models.CharField(max_length=120)
    tier = models.PositiveSmallIntegerField()
    value = models.DecimalField(max_digits=14, decimal_places=2)
    reached_goal = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["username"]


class BattleRequest(models.Model):
    """Pedido de batalha oficial (passo 3.3): o criador pede pelo modelo oficial do roteiro (duas datas, a hora, rounds,
    diamantes que quer fazer, outra agência, banner); a gestão confirma com o oponente e a faixa de diamantes esperada.
    Regras em engage/battles.py."""

    KINDS = [("oficial", "Batalha oficial"), ("especial", "Batalha especial"), ("pk", "PK agendada"), ("cohost", "Cohost"), ("tematica", "LIVE temática")]
    STATUS = [("pendente", "Aguardando a Hera"), ("aprovada", "Confirmada"), ("outro_horario", "Sugerido outro dia ou hora"), ("recusada", "Não deu desta vez"), ("realizada", "Realizada")]
    ROUNDS = [(1, "1 round"), (3, "3 rounds")]
    ROUNDS_ASK = [(1, "1 round"), (3, "3 rounds"), (0, "Tanto faz")]  # no pedido; a gestão confirma 1 ou 3
    MAX_OTHER_OPTIONS = 3
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="battle_requests")
    kind = models.CharField("tipo", max_length=20, choices=KINDS)
    date = models.DateField("data")
    time = models.TimeField("horário")
    other_options = models.JSONField("outras opções de dia e hora", default=list, blank=True,
                                     help_text='Lista de {"date": "AAAA-MM-DD", "time": "HH:MM"} oferecidas pelo criador.')
    rounds = models.PositiveSmallIntegerField("rounds", choices=ROUNDS_ASK, default=1)
    duration_min = models.PositiveSmallIntegerField("duração (min)", default=60)
    goal_diamonds = models.PositiveIntegerField("diamantes que quer fazer", null=True, blank=True)
    other_agency_ok = models.BooleanField("pode ser com criador de outra agência", null=True, blank=True)
    banner_help = models.BooleanField("quer ajuda com o banner", default=False)
    expected_range = models.CharField("diamantes esperados (faixa)", max_length=60, blank=True)
    confirmed_at = models.DateTimeField("confirmada em", null=True, blank=True)
    checklist_done = models.JSONField("itens do checklist marcados pelo criador", default=list, blank=True)
    opponent = models.ForeignKey(CommunityProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", verbose_name="com quem")
    opponent_text = models.CharField("com quem (texto livre)", max_length=120, blank=True)
    promote = models.BooleanField("divulgar no Grupo de Avisos", default=False)
    notes = models.TextField("observações", blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="pendente")
    manager_reply = models.CharField("resposta da gestora", max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-time"]

    @property
    def other_options_display(self):
        """Outras opções de dia e hora, prontas para mostrar (ex.: '14/11 às 20:00')."""
        import datetime as dt

        out = []
        for o in self.other_options or []:
            try:
                d, t = dt.date.fromisoformat(o["date"]), dt.time.fromisoformat(o["time"])
            except (KeyError, TypeError, ValueError):
                continue
            out.append(f"{d:%d/%m} às {t:%H:%M}")
        return out

    def crosses_tiktok_day(self):
        """O dia TikTok vira às 21h de Brasília: LIVE que cruza esse horário divide as horas em 2 dias."""
        start = self.time.hour * 60 + self.time.minute
        return start < 21 * 60 < start + self.duration_min


class CreatorPlan(models.Model):
    """Meu plano (passo 3.6): os dias de LIVE que o próprio criador escolhe e os lembretes que ele liga.

    É do criador: só ele grava (regra também no banco, web/migrations/0009). A gestão lê, sem editar.
    O app nunca sugere dias nem compara o plano com o que aconteceu. Lembretes começam desligados (visão,
    "Risco trabalhista"), menos "campanha nova", que começa ligado (decisão de 02/12/2026). Regras em engage/plan.py."""

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="plan")
    live_days = models.CharField("dias de LIVE escolhidos", max_length=7, blank=True,
                                 help_text="Dias da semana, 0 = segunda ... 6 = domingo (ex.: '024').")
    remind_live_day = models.BooleanField("lembrete: hoje é um dos meus dias de LIVE", default=False)
    remind_battle = models.BooleanField("lembrete: minha batalha oficial é amanhã", default=False)
    remind_campaign = models.BooleanField("lembrete: campanha que fecha hoje", default=False)
    remind_lesson = models.BooleanField("lembrete: módulo novo na Hera Academy", default=False)
    # decisão da Mariana de 02/12/2026: o único lembrete que começa ligado (os lembretes ficam no Perfil)
    remind_new_campaign = models.BooleanField("lembrete: campanha nova para mim", default=True)
    known_modules = models.JSONField("módulos já abertos na última rotina", null=True, blank=True)
    known_campaigns = models.JSONField("campanhas já vistas na última rotina", null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class CreatorGoal(models.Model):
    """Objetivo escrito pelo próprio criador no Meu plano (passo 3.6). Não é a meta individual removida em 14/11:
    ninguém da gestão cria nem edita objetivo. O criador muda, marca "consegui" ou apaga quando quiser."""

    KINDS = [("nivel", "Chegar a um nível"), ("livre", "Do meu jeito")]
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="goals")
    kind = models.CharField(max_length=10, choices=KINDS, default="livre")
    level = models.PositiveSmallIntegerField("nível", null=True, blank=True)
    text = models.CharField("texto", max_length=140, blank=True)
    done_at = models.DateTimeField("consegui em", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["done_at", "created_at"]


class MonthTip(models.Model):
    """Dica da Hera escrita pela gestora para o resumo de um mês no app (pedido da Mariana de 19/11/2026).

    Aparece no resumo do mês do criador, no lugar de uma das dicas automáticas. O criador lê a dele; só quem edita o
    criador grava (regra também no banco). Regras em web/month_summary.py."""

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="month_tips")
    month = models.DateField("mês do resumo")
    text = models.CharField("dica", max_length=240)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("creator", "month")]


class Achievement(models.Model):
    """Uma conquista do criador (passo 5.3; plano da Mariana de 26/11/2026, pasta HERA\\creator-hub\\conquistas).

    Gravada com a data em que foi conquistada e **nunca apagada**, mesmo que os números mudem depois (regras em
    engage/achievements.py). Uma linha por conquista (`code`); as que se repetem ("1 milhão de novo", recorde pessoal)
    atualizam a mesma linha (`count`, `value`, `achieved_on`). `before_app` = quem entrou antes do app recebeu sem
    data, com o selo "antes do app". O recorte das ondas fica guardado para a carta não mudar.
    O criador lê as dele; a gestão lê as da carteira; só o sistema grava (RLS em web/migrations/0018)."""

    TRACKS = [("comeco", "Começo"), ("niveis", "Níveis"), ("mes", "Melhor mês"), ("casa", "Tempo de casa"),
              ("ind", "Indicações"), ("esp", "Conquista especial")]
    SOURCES = [("dados", "Dos dados do Backstage"), ("antes", "Antes do app"), ("gestao", "Registrada pela gestão"),
               ("especial", "Conquista especial")]

    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="achievements")
    code = models.CharField(max_length=40)
    track = models.CharField(max_length=8, choices=TRACKS)
    achieved_on = models.DateField("conquistada em", null=True, blank=True)
    before_app = models.BooleanField("antes do app", default=False)
    month = models.DateField("mês (conquistas de mês fechado)", null=True, blank=True)
    count = models.PositiveSmallIntegerField("quantas vezes (1 milhão de novo)", default=1)
    value = models.BigIntegerField("valor (recorde pessoal, em diamantes)", null=True, blank=True)
    num = models.CharField("número da carta (especial e recorde)", max_length=4, blank=True)
    lab = models.CharField("legenda da carta (especial)", max_length=12, blank=True)
    title = models.CharField("nome (conquista especial)", max_length=80, blank=True)
    text = models.CharField("texto (conquista especial)", max_length=240, blank=True)
    crop_x = models.SmallIntegerField(default=0)
    crop_y = models.SmallIntegerField(default=0)
    source = models.CharField(max_length=10, choices=SOURCES, default="dados")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notified_at = models.DateTimeField("aviso no sininho", null=True, blank=True)

    class Meta:
        unique_together = [("creator", "code")]
        ordering = ["achieved_on", "created_at"]
        verbose_name = "conquista"

    def __str__(self):
        return f"{self.code} · {self.creator_id}"


class AchievementRequest(models.Model):
    """Pedido de conquista às sócias (passo 5.3, etapa e; plano de 26/11/2026). Dois tipos:

    - **especial**: a gestão propõe na ficha a "Conquista especial Hera", com nome, texto, número (até 3 caracteres) e
      legenda (até 12); pode ter prêmio em diamantes na LIVE. Aparece só na tela do próprio criador.
    - **marco**: marco de Melhor mês (ou Graduação) de antes de outubro de 2026, que não está nos dados. A gestão
      registra o mês, guarda o print do Backstage no drive dela (o print não vem para o app, como no 1:1) e diz se o
      troféu ou a placa já foi entregue.

    As sócias decidem no Painel (ApprovalRequest "conquista"); aprovado, a conquista é gravada pelo sistema
    (engage/achievement_admin.py:on_decided). O criador nunca lê esta tabela (RLS em web/migrations/0020)."""

    KINDS = [("especial", "Conquista especial"), ("marco", "Marco antigo")]
    creator = models.ForeignKey(Creator, on_delete=models.CASCADE, related_name="achievement_requests")
    kind = models.CharField(max_length=10, choices=KINDS)
    code = models.CharField("conquista (marco antigo)", max_length=40, blank=True)
    month = models.DateField("mês do marco", null=True, blank=True)
    title = models.CharField("nome", max_length=80, blank=True)
    text = models.CharField("texto", max_length=240, blank=True)
    num = models.CharField("número da carta", max_length=3, blank=True)
    lab = models.CharField("legenda da carta", max_length=12, blank=True)
    diamonds = models.PositiveIntegerField("prêmio em diamantes na LIVE", null=True, blank=True)
    delivered_on = models.DateField("troféu ou placa já entregue em", null=True, blank=True)
    print_saved = models.BooleanField("guardei o print do Backstage no meu drive", default=False)
    approval = models.OneToOneField("crm.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="achievement_request")
    achievement = models.ForeignKey(Achievement, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    requested_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    requested_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-requested_at"]


class FirstLiveCheckin(models.Model):
    """Marco da primeira LIVE (etapa 5, passo 5.1; visão, "Marco da primeira LIVE"; textos aprovados como provisórios
    pela Mariana em 23/11/2026). As três perguntas opcionais, de um toque, que o criador responde no cartão do Meu
    progresso. Só o criador grava; a gestão lê (ficha e fila). Regras em engage/first_live.py."""

    HARDEST = [("o_que_falar", "Saber o que falar"), ("vergonha", "Vergonha"), ("tecnica", "Parte técnica"),
               ("pouca_gente", "Pouca gente"), ("nada", "Nada")]
    FEELING = [("gostei", "Gostei 😊"), ("mais_ou_menos", "Mais ou menos 😐"), ("dificil", "Foi difícil 😣")]
    HELP = [("o_que_falar", "O que falar na LIVE"), ("tecnica", "Parte técnica"), ("publico", "Como atrair público"),
            ("batalhas", "Batalhas"), ("nada", "Nada por enquanto")]

    creator = models.OneToOneField(Creator, on_delete=models.CASCADE, related_name="first_live_checkin")
    live_date = models.DateField("dia da 1ª LIVE")
    hardest = models.CharField("o que foi mais difícil", max_length=16, choices=HARDEST, blank=True)
    feeling = models.CharField("como se sentiu", max_length=16, choices=FEELING, blank=True)
    help = models.CharField("com o que quer ajuda agora", max_length=16, choices=HELP, blank=True)
    answered_at = models.DateTimeField("última resposta", null=True, blank=True)
    closed_at = models.DateTimeField("fechou o cartão", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def answered(self):
        return bool(self.hardest or self.feeling or self.help)

    @property
    def complete(self):
        return bool(self.hardest and self.feeling and self.help)

    def summary(self):
        """Uma linha para a gestão: "mais difícil: vergonha · sentiu: mais ou menos · ajuda: o que falar na LIVE"."""
        parts = []
        if self.hardest:
            parts.append(f"mais difícil: {self.get_hardest_display().lower()}")
        if self.feeling:
            parts.append(f"sentiu: {self.get_feeling_display().rsplit(' ', 1)[0].lower()}")
        if self.help:
            parts.append(f"quer ajuda: {self.get_help_display().lower()}")
        return " · ".join(parts)
