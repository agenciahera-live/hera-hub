from .access import get_agency, staff_roles


def hera_context(request):
    ctx = {}
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return ctx
    roles = staff_roles(user)
    ctx.update({
        "hera_roles": roles,
        "is_staff_user": bool(roles),
        "is_admin_user": "admin" in roles,
        "hera_partner_only": roles == {"gestor_parceira"},  # gestora parceira (etapa 6): menu só com o método
        "hera_leads_only": roles == {"recrutadora"},  # só recrutadora (16/12/2026): menu só com os leads
        "unread_notifications": user.notifications.filter(read_at__isnull=True).count(),
        "agency": get_agency(user),
    })
    if "recrutadora" in roles and ctx["agency"] is not None:  # leads (16/12/2026): contador de leads novos no menu
        from crm.leads import new_count

        ctx["hera_new_leads"] = new_count(user, ctx["agency"])
        from crm.library import unread_count  # biblioteca (etapa 5, 21/12/2026): materiais com versão nova

        ctx["hera_new_materials"] = unread_count(user, ctx["agency"])
    if "admin" in roles and ctx["agency"] is not None:  # seção 4 dos leads: pedidos de convite que ninguém marcou como enviado
        from crm.invites import pending_count

        ctx["hera_invites_pending"] = pending_count(ctx["agency"])
    creator = getattr(user, "creator", None) if not roles else None
    if creator is not None:
        from web.services import manager_contact

        ctx["manager_link"] = manager_contact(creator)
    return ctx

