"""Biblioteca de materiais das recrutadoras (etapa 5, 21/12/2026).

As sócias cadastram cada material em Configurações (texto simples, formatado na tela) e publicam versões novas; a
recrutadora vê a versão vigente e o aviso "versão nova" até abrir. Os materiais são da Hera e confidenciais pelos
contratos: só quem está logada vê, sem link público e sem download. RLS em web/migrations/0033.
"""
import markdown

from .models import LibraryMaterial, MaterialRead


def materials(user, agency):
    """Materiais vigentes, com `is_new` quando a recrutadora ainda não abriu a versão atual."""
    items = list(LibraryMaterial.objects.filter(agency=agency, archived=False))
    seen = dict(MaterialRead.objects.filter(material__in=items, user=user).values_list("material_id", "version"))
    for m in items:
        m.is_new = seen.get(m.pk, 0) < m.version
    return items


def unread_count(user, agency):
    return sum(1 for m in materials(user, agency) if m.is_new)


def mark_read(user, material):
    MaterialRead.objects.update_or_create(material=material, user=user,
                                          defaults={"agency_id": material.agency_id, "version": material.version})


def render(body):
    """Texto simples → HTML bonito (títulos, listas, negrito, tabelas e as mensagens com > em destaque). O HTML
    escrito à mão é escapado: só a formatação simples vale."""
    safe = (body or "").replace("&", "&amp;").replace("<", "&lt;")
    return markdown.markdown(safe, extensions=["tables", "sane_lists"], output_format="html")
