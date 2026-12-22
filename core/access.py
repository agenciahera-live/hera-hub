"""Camada de acesso no Django (primeira camada). A segunda camada é o RLS no Postgres.

- scoped_creators: o que é do usuário (carteira, recrutados, grupo parceiro; sócias veem tudo). Listas e relatórios.
- visible_creators: o mesmo, mais a carteira que ele cobre hoje ("Hoje não trabalho"). Ficha e ações de contato.
"""
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from .models import Membership, Role, STAFF_ROLES


def staff_roles(user):
    if not user.is_authenticated:
        return set()
    cache = getattr(user, "_hera_roles", None)
    if cache is None:
        cache = set(Membership.objects.filter(user=user, active=True).values_list("role", flat=True)) & set(STAFF_ROLES)
        user._hera_roles = cache
    return cache


def get_agency(user):
    if not user.is_authenticated:
        return None
    cache = getattr(user, "_hera_agency", None)
    if cache is None:
        m = Membership.objects.filter(user=user, active=True).select_related("agency").first()
        cache = m.agency if m else None
        if cache is None and hasattr(user, "creator"):
            try:
                cache = user.creator.agency
            except Exception:
                cache = None
        user._hera_agency = cache
    return cache


def leads_only(user):
    """Só recrutadora (sem outro papel da Hera): vê apenas os leads (Meus leads, Leads livres, Adicionar lead).
    Decisão da Mariana em 16/12/2026: as outras telas da gestão não são para ela."""
    return staff_roles(user) == {Role.RECRUTADORA}


def require_roles(user, *roles):
    if not staff_roles(user) & set(roles):
        raise PermissionDenied


# ------------------------------------------------------------------ gestora parceira (etapa 6, decisões de 02/12/2026)
# A gestora de Lunow ou Impulse entra com login próprio e enxerga o grupo inteiro dela (1A). Quando um grupo tem
# gestora parceira ativa, as gestoras da Hera deixam de ver os criadores desse grupo; as sócias continuam vendo tudo
# (2A). Espelha as funções hera_partner_managed e hera_partner_manager_of do banco (web/migrations/0023).
def partner_managers(agency):
    """{grupo parceiro: gestora parceira} dos grupos que têm gestora parceira ativa (a mais antiga, se houver duas)."""
    out = {}
    for pg, uid in (Membership.objects.filter(agency=agency, role=Role.GESTOR_PARCEIRA, active=True, partner_group__isnull=False)
                    .order_by("pk").values_list("partner_group_id", "user_id")):
        out.setdefault(pg, uid)
    return out


def partner_group_ids(user):
    """Grupos parceiros de que este usuário é gestora parceira ativa."""
    if not user.is_authenticated:
        return set()
    return set(Membership.objects.filter(user=user, role=Role.GESTOR_PARCEIRA, active=True, partner_group__isnull=False)
               .values_list("partner_group_id", flat=True))


def sees_campaign(user, camp):
    """A gestora parceira vê só as campanhas lidas do Backstage: as do TikTok todas (3A) e as Campanhas da Agência só as
    que uma sócia liberou para o grupo dela (`Campaign.partner_viewers`, decisão de 22/12/2026). Nunca as cadastradas à mão.
    Quem não é só gestora parceira vê todas."""
    if not partner_only(user):
        return True
    if not camp.read_at:
        return False
    return camp.backstage_tab != "agencia" or camp.partner_viewers.filter(pk__in=partner_group_ids(user)).exists()


def partner_only(user):
    """Só gestora parceira (sem outro papel da Hera): usa a fila, a ficha, as mensagens, o 1:1 e a Academy dos criadores
    dela; não vê campanhas internas, premiações, Indique e ganhe, Painel das sócias, Carteiras, Configurações e Importar."""
    return staff_roles(user) == {Role.GESTOR_PARCEIRA}


def scoped_creators(user):
    """Creators que este usuário pode ver na gestão (espelha as políticas de RLS)."""
    from crm.models import Creator

    agency = get_agency(user)
    roles = staff_roles(user)
    qs = Creator.objects.filter(agency=agency)
    if roles & {Role.ADMIN, Role.ANALISTA, Role.FINANCEIRO}:
        return qs
    q = Creator.objects.none()
    if Role.GESTORA in roles:
        q = q | qs.filter(assignments__manager=user, assignments__valid_to__isnull=True).exclude(
            partner_group_id__in=list(partner_managers(agency)))
    if Role.RECRUTADORA in roles:
        q = q | qs.filter(recruited_by=user)
    if Role.GESTOR_PARCEIRA in roles:
        q = q | qs.filter(partner_group_id__in=list(partner_group_ids(user)))
    return q.distinct()


def can_edit_creator(user, creator):
    roles = staff_roles(user)
    if Role.ADMIN in roles:
        return True
    if Role.GESTOR_PARCEIRA in roles and creator.partner_group_id and creator.partner_group_id in partner_group_ids(user):
        return True
    if Role.GESTORA in roles and creator.partner_group_id not in partner_managers(creator.agency_id):
        return creator.assignments.filter(manager=user, valid_to__isnull=True).exists()
    return False


# ------------------------------------------------------------------ cobertura ("Hoje não trabalho")
# Quem cobre a gestora ausente enxerga a carteira dela só naquele dia e só pode registrar o contato:
# "Enviei", "Respondeu", "O criador me escreveu" e nota. Espelha as funções hera_covers e hera_staff_can_contact do banco.
# A visão dizia "uma das sócias ou uma recrutadora"; em 16/12/2026 a Mariana decidiu que a recrutadora fica só com os
# leads, então só uma sócia cobre (web/migrations/0028 faz o mesmo no banco).
COVER_ROLES = {Role.ADMIN}


def covered_manager_ids(user):
    """Gestoras ausentes hoje que este usuário cobre (lista vazia para quem não cobre ninguém)."""
    from crm.models import Absence

    if not user.is_authenticated or not staff_roles(user) & COVER_ROLES:
        return []
    return list(Absence.objects.filter(agency=get_agency(user), cover=user, day=timezone.localdate(), cancelled_at__isnull=True)
                .values_list("manager_id", flat=True))


def covering_creators(user):
    """Criadores das carteiras que este usuário cobre hoje."""
    from crm.models import Creator

    ids = covered_manager_ids(user)
    if not ids:
        return Creator.objects.none()
    agency = get_agency(user)
    return (Creator.objects.filter(agency=agency, assignments__manager_id__in=ids, assignments__valid_to__isnull=True)
            .exclude(partner_group_id__in=list(partner_managers(agency))).distinct())


def covers_creator(user, creator):
    ids = covered_manager_ids(user)
    return (bool(ids) and creator.partner_group_id not in partner_managers(creator.agency_id)
            and creator.assignments.filter(manager_id__in=ids, valid_to__isnull=True).exists())


def visible_creators(user):
    """Tudo o que este usuário pode abrir: o que é dele (scoped_creators) mais o que ele cobre hoje.
    As listas e os relatórios continuam usando scoped_creators; a ficha e as ações de contato usam esta."""
    from django.db.models import Q

    from crm.models import Creator

    ids = covered_manager_ids(user)
    if not ids:
        return scoped_creators(user)
    return Creator.objects.filter(agency=get_agency(user)).filter(
        Q(pk__in=scoped_creators(user).values("pk")) | Q(pk__in=covering_creators(user).values("pk"))).distinct()


def can_contact_creator(user, creator):
    """Pode registrar contato (Enviei, Respondeu, nota): quem edita o criador ou quem cobre a carteira dele hoje."""
    return can_edit_creator(user, creator) or covers_creator(user, creator)


# ------------------------------------------------------------------ carteira
def assign_manager(creator, manager, by=None, automatic=False):
    """Troca a gestora do creator mantendo o histórico. O histórico do criador (contatos, notas, 1:1) vai junto,
    porque pertence ao criador: a nova gestora passa a ver tudo, e a anterior deixa de ver."""
    from crm.models import PortfolioAssignment

    now = timezone.now()
    current = creator.assignments.filter(valid_to__isnull=True).first()
    if current and current.manager_id == manager.id:
        return current
    creator.assignments.filter(valid_to__isnull=True).update(valid_to=now)
    return PortfolioAssignment.objects.create(creator=creator, manager=manager, valid_from=now, assigned_by=by,
                                              automatic=automatic)


def unassign_manager(creator):
    """Tira o creator da carteira atual (fica sem gestora, só com as sócias). O histórico fica guardado."""
    return creator.assignments.filter(valid_to__isnull=True).update(valid_to=timezone.now())


def default_manager(agency, settings_=None):
    """A gestora padrão dos criadores novos (Configurações da agência), se ainda for gestora ativa da agência."""
    from .models import AgencySettings

    st = settings_ or AgencySettings.objects.filter(agency=agency).first()
    if not st or not st.default_manager_id:
        return None
    ok = Membership.objects.filter(user_id=st.default_manager_id, agency=agency, role=Role.GESTORA, active=True).exists()
    return st.default_manager if ok else None


def auto_assign_new(creator, settings_=None):
    """Carteira automática (decisão de 01/12/2026): o criador novo entra na carteira da gestora padrão.
    Fica de fora quem vem de grupo marcado "fica fora da carteira automática" (Lunow, Impulse) e quem chegou sem
    grupo na leitura (não dá para saber se é da Hera). Só para criador sem carteira nenhuma até hoje: nunca desfaz
    uma escolha das sócias. Devolve a carteira criada ou None."""
    pg = creator.partner_group
    if pg is None or pg.outside_auto_portfolio or creator.assignments.exists():
        return None
    if pg.pk in partner_managers(creator.agency_id):  # grupo com gestora parceira (etapa 6): fica com ela
        return None
    mgr = default_manager(creator.agency, settings_)
    return assign_manager(creator, mgr, automatic=True) if mgr else None


def can_reassign(user, creator):
    """Quem pode passar o criador para outra carteira: as sócias, ou a gestora padrão para os criadores da carteira dela."""
    roles = staff_roles(user)
    if Role.ADMIN in roles:
        return True
    if Role.GESTORA not in roles:
        return False
    mgr = default_manager(creator.agency)
    return bool(mgr and mgr.pk == user.pk and can_edit_creator(user, creator))
