"""Cadastros de conteúdo e configurações (Admin e Conteúdo)."""
from django import forms
from django.contrib import admin

from core.access import get_agency
from core.models import Agency, AgencySettings, AuditLog, Membership, PartnerGroup
from crm.models import AboutQuestion, Lead, LeadChannel, LeadInvite, OnboardingItem, ReferralBand
from data.models import GroupRule, ImportTemplate, TierRule
from engage import models as M
from engage.services import publish_announcement

GROUP_CHOICES = [(g, g) for g in ["Primeiro Mês", "Bronze", "Prata", "Ouro", "Diamante"]]
TIER_CHOICES = [(str(t), f"Tier {t}") for t in range(1, 11)]


class AudienceForm(forms.ModelForm):
    audience_groups = forms.MultipleChoiceField(label="Grupos (vazio = todos)", choices=GROUP_CHOICES, required=False, widget=forms.CheckboxSelectMultiple)
    audience_tiers = forms.MultipleChoiceField(label="Tiers (vazio = todos)", choices=TIER_CHOICES, required=False, widget=forms.CheckboxSelectMultiple)

    def clean_audience_tiers(self):
        return [int(t) for t in self.cleaned_data["audience_tiers"]]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        if self.instance.pk:
            self.initial["audience_tiers"] = [str(t) for t in (self.instance.audience_tiers or [])]


class AgencyScopedAdmin(admin.ModelAdmin):
    """Mostra e grava sempre na agência do usuário logado."""

    agency_field = "agency"
    exclude = ("agency",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        ag = get_agency(request.user)
        return qs.filter(**{self.agency_field: ag}) if ag else qs.none()

    def save_model(self, request, obj, form, change):
        if not change and hasattr(obj, "agency_id") and not obj.agency_id:
            obj.agency = get_agency(request.user)
        super().save_model(request, obj, form, change)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "audience_partners":
            kwargs["queryset"] = PartnerGroup.objects.filter(agency=get_agency(request.user))
            kwargs["widget"] = forms.CheckboxSelectMultiple
        return super().formfield_for_manytomany(db_field, request, **kwargs)


class ParticipantInline(admin.TabularInline):
    model = M.CampaignParticipant
    extra = 1
    verbose_name = "participante (lista fechada)"
    verbose_name_plural = "participantes (deixe vazio para usar o público acima)"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "creator":
            from crm.models import Creator

            kwargs["queryset"] = Creator.objects.filter(agency=get_agency(request.user)).exclude(status__in=["saiu", "anonimizado"]).order_by("username")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(M.Campaign)
class CampaignAdmin(AgencyScopedAdmin):
    form = AudienceForm
    inlines = [ParticipantInline]
    list_display = ("name", "source", "start", "end", "metric", "published")
    list_filter = ("source", "published")
    exclude = ("agency",)


@admin.register(M.Announcement)
class AnnouncementAdmin(AgencyScopedAdmin):
    form = AudienceForm
    list_display = ("title", "publish_at", "pinned", "notified")
    exclude = ("agency", "created_by")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        from django.utils import timezone

        if form.instance.publish_at <= timezone.now():
            publish_announcement(form.instance)


class LessonForm(forms.ModelForm):
    """Decisão 4-A da Mariana (02/12/2026): o cadastro de aula aceita só link do YouTube (o vídeo toca no app e o app
    mede o progresso; não existe mais "Marquei como assistida"). Aula antiga com outro link pode ser salva sem trocar."""

    class Meta:
        model = M.Lesson
        fields = "__all__"

    def clean_video_url(self):
        from engage.lesson_progress import youtube_id

        url = self.cleaned_data.get("video_url", "")
        unchanged = self.instance.pk and self.instance.video_url == url
        if url and not youtube_id(url) and not unchanged:
            raise forms.ValidationError("Use um link do YouTube (de preferência um vídeo “não listado” com incorporação permitida).")
        return url


class LessonInline(admin.TabularInline):
    model = M.Lesson
    form = LessonForm
    extra = 1
    readonly_fields = ("video_no_app",)

    @admin.display(description="vídeo no app")
    def video_no_app(self, obj):
        """Link do YouTube toca dentro do app e mede o progresso; outro link abre fora (pedido de 01/12/2026)."""
        from engage.lesson_progress import EMBED_ERRORS, youtube_id

        if not obj or not obj.pk:
            return "—"
        if obj.embed_error_at:
            return f"⚠️ não toca no app: {EMBED_ERRORS.get(obj.embed_error_code, 'erro do YouTube')}"
        return "toca no app (YouTube)" if youtube_id(obj.video_url) else "abre fora do app"


@admin.register(M.Course)
class CourseAdmin(AgencyScopedAdmin):
    form = AudienceForm
    inlines = [LessonInline]
    list_display = ("title", "order", "opens_on", "opens_level", "published")
    fields = ("title", "description", "order", "opens_on", "opens_level", "published",
              "audience_groups", "audience_tiers", "audience_partners", "only_first_month")


@admin.register(M.Tip)
class TipAdmin(AgencyScopedAdmin):
    form = AudienceForm
    list_display = ("text", "active")


@admin.register(M.PartnerOffer)
class OfferAdmin(AgencyScopedAdmin):
    form = AudienceForm
    list_display = ("brand", "title", "category", "coupon", "affiliate", "active", "valid_until")


class QuestionInline(admin.TabularInline):
    model = M.SurveyQuestion
    extra = 1


@admin.register(M.Survey)
class SurveyAdmin(AgencyScopedAdmin):
    form = AudienceForm
    inlines = [QuestionInline]
    list_display = ("title", "opens_at", "closes_at", "anonymous")


@admin.register(M.FaqItem)
class FaqAdmin(AgencyScopedAdmin):
    list_display = ("question", "category", "helpful", "not_helpful", "active")
    list_filter = ("category", "active")
    search_fields = ("question", "keywords", "answer")


@admin.register(M.MessageTemplate)
class TemplateAdmin(AgencyScopedAdmin):
    """A tela própria da biblioteca é /gestao/mensagens/. Aqui vale a mesma regra: verificador de tom e histórico de versões."""

    list_display = ("code", "variant", "stage", "title", "source")
    list_filter = ("stage", "source")
    search_fields = ("code", "title", "body")
    exclude = ("agency", "marketing")

    def save_model(self, request, obj, form, change):
        obj._editor = request.user  # o sinal em engage/apps.py guarda a versão anterior com quem mudou
        super().save_model(request, obj, form, change)


@admin.register(TierRule)
class TierRuleAdmin(AgencyScopedAdmin):
    list_display = ("tier", "min_diamonds", "phase")


@admin.register(GroupRule)
class GroupRuleAdmin(AgencyScopedAdmin):
    list_display = ("name", "tier_min", "tier_max", "order")


@admin.register(OnboardingItem)
class OnboardingItemAdmin(AgencyScopedAdmin):
    list_display = ("order", "day", "label", "anchor", "auto_rule")


@admin.register(PartnerGroup)
class PartnerGroupAdmin(AgencyScopedAdmin):
    list_display = ("name", "is_direct", "streamer_access_enabled", "outside_auto_portfolio")


class AboutQuestionForm(forms.ModelForm):
    """A pergunta aparece na tela do criador: passa pelo verificador de tom (sem meta, prazo, horário, texto só no
    feminino, "gestora" etc.)."""

    class Meta:
        model = AboutQuestion
        exclude = ("agency",)

    def clean(self):
        from engage.tom import verificar_tom

        data = super().clean()
        problems = verificar_tom(" ".join(filter(None, [data.get("text"), data.get("help")])))
        if problems:
            raise forms.ValidationError(f"O app do criador não usa {', '.join(problems)}. Ajuste o texto.")
        return data


@admin.register(AboutQuestion)
class AboutQuestionAdmin(AgencyScopedAdmin):
    """“Sobre mim” do Perfil (02/12/2026): as sócias acrescentam e mudam as perguntas. Para tirar uma, desmarque “ativa”
    (as respostas ficam guardadas na ficha)."""

    form = AboutQuestionForm
    list_display = ("text", "order", "active")
    list_editable = ("order", "active")


@admin.register(ReferralBand)
class ReferralBandAdmin(AgencyScopedAdmin):
    """Faixas do Indique e ganhe (passo 4.7): mês da pessoa indicada, horas e dias válidos mínimos e o bônus."""

    list_display = ("program_month", "min_hours", "min_valid_days", "amount")
    list_filter = ("program_month",)


@admin.register(AgencySettings)
class AgencySettingsAdmin(AgencyScopedAdmin):
    def has_add_permission(self, request):
        return False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "default_manager":  # só gestoras ativas da agência (carteira automática, 01/12/2026)
            from django.contrib.auth import get_user_model

            kwargs["queryset"] = get_user_model().objects.filter(
                memberships__agency=get_agency(request.user), memberships__role="gestora", memberships__active=True).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class MembershipForm(forms.ModelForm):
    """Gestora parceira (etapa 6): o papel precisa do grupo dela (Lunow, Impulse), e só ela usa o campo grupo."""

    class Meta:
        model = Membership
        exclude = ("agency", "covered_by")

    def clean(self):
        data = super().clean()
        role, pg = data.get("role"), data.get("partner_group")
        if role == "gestor_parceira":
            if pg is None:
                self.add_error("partner_group", "Escolha o grupo parceiro desta gestora (ex.: Lunow ou Impulse).")
            elif pg.is_direct:
                self.add_error("partner_group", "A gestora parceira cuida de um grupo parceiro, não dos criadores diretos da Hera.")
        elif pg is not None:
            self.add_error("partner_group", "O grupo parceiro só vale para o papel Gestora parceira. Deixe em branco.")
        # Leads (16/12/2026): o identificador é da recrutadora e não pode repetir entre as recrutadoras da agência.
        code = (data.get("lead_code") or "").strip().lower()
        data["lead_code"] = code
        if code and role != "recrutadora":
            self.add_error("lead_code", "O identificador nos leads só vale para o papel Recrutadora. Deixe em branco.")
        elif code:
            agency = self.instance.agency_id or getattr(self, "_agency_id", None)
            same = Membership.objects.filter(role="recrutadora", lead_code__iexact=code)
            if agency:
                same = same.filter(agency_id=agency)
            if self.instance.pk:
                same = same.exclude(pk=self.instance.pk)
            if data.get("user"):
                same = same.exclude(user=data["user"])
            if same.exists():
                self.add_error("lead_code", "Outra recrutadora já usa este identificador.")
        return data


@admin.register(Membership)
class MembershipAdmin(AgencyScopedAdmin):
    form = MembershipForm
    exclude = ("agency", "covered_by")  # "quem cobre" é definido na tela Carteiras (só sócia ou recrutadora)
    list_display = ("user", "role", "partner_group", "lead_code", "phone", "active")
    list_filter = ("role", "active")
    search_fields = ("user__email",)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        ag = get_agency(request.user)
        form._agency_id = ag.pk if ag else None  # identificador dos leads: não repete na agência
        return form

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "partner_group":  # só grupos parceiros da agência (a Hera direta fica de fora)
            kwargs["queryset"] = PartnerGroup.objects.filter(agency=get_agency(request.user), is_direct=False).order_by("name")
            kwargs["help_text"] = "Só para o papel Gestora parceira: ela vê e cuida de todos os criadores deste grupo."
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(LeadChannel)
class LeadChannelAdmin(AgencyScopedAdmin):
    """Canais de origem dos leads (16/12/2026). Conta oficial e Julia são da rotina; para tirar um canal, desmarque
    “ativo” (os atendimentos antigos continuam com ele)."""

    list_display = ("name", "code", "routine_only", "asks_account", "detail_required", "active", "order")
    list_editable = ("active", "order")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Lead)
class LeadAdmin(AgencyScopedAdmin):
    """Só para apagar um lead (ex.: os leads de teste @teste_hub_...). O dia a dia dos leads fica em Gestão → Leads."""

    list_display = ("username", "instagram", "name", "potential", "agenciado_on", "created_at")
    search_fields = ("username", "instagram", "name")
    fields = ("username", "instagram", "name", "potential", "potential_reason", "agenciado_on")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser  # só as sócias


@admin.register(LeadInvite)
class LeadInviteAdmin(LeadAdmin):
    """Só para apagar um convite (ex.: os de teste @teste_hub_...). O dia a dia fica na ficha do lead e em Gestão → Convites."""

    list_display = ("username", "status", "channel_code", "received_on", "marked_at")
    search_fields = ("username",)
    fields = ("username", "status", "channel_code", "received_on", "marked_at", "notified_at")
    readonly_fields = fields


@admin.register(ImportTemplate)
class ImportTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "agency")


@admin.register(AuditLog)
class AuditLogAdmin(AgencyScopedAdmin):
    list_display = ("at", "actor", "action", "target")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
