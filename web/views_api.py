"""Porta de importação (sem login): o Claude envia aqui o arquivo da leitura diária do Backstage.

    POST /api/importacao/backstage/
    Authorization: Bearer <chave gerada pelas sócias em Importar dados>
    formulário com o campo "file" = planilha "Dados do criador" (.xlsx ou .csv)

Resposta em JSON. 200 = os dados entraram (ou o arquivo era repetido). 422 = o arquivo chegou, mas não foi gravado.
Toda a regra fica em data/port.py; aqui só se confere a chave e o arquivo.
"""
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from data import port

logger = logging.getLogger(__name__)


def _json(data, status):
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})  # acentos legíveis no terminal


def _fail(status, message):
    return _json({"ok": False, "situacao": "recusado", "mensagem": message}, status)


@csrf_exempt  # não há sessão nem cookie: quem autoriza é a chave no cabeçalho
@require_POST
def import_backstage(request):
    kind, _, token = request.headers.get("Authorization", "").partition(" ")
    key = port.key_for_token(token) if kind.lower() == "bearer" else None
    if key is None:
        return _fail(401, "Chave inválida ou cancelada. Peça às sócias uma chave nova em Importar dados.")
    f = request.FILES.get("file")
    if f is None:
        return _fail(400, "Envie a planilha no campo “file” do formulário.")
    if f.size > port.MAX_BYTES:
        return _fail(413, "Arquivo grande demais para ser a planilha do Backstage.")
    try:
        result = port.receive(key.agency, f.read(), f.name)
    except Exception:
        # Erro inesperado ao gravar: nada fica pela metade (a gravação é uma transação só). O detalhe vai para o log.
        logger.exception("Porta de importação: erro ao receber %s", f.name)
        return _fail(500, "Erro interno ao gravar a leitura. Nada foi alterado. Plano B: subir a planilha pela tela.")
    return _json(result.as_dict(), result.http_status)


MAX_JSON_BYTES = 5 * 1024 * 1024


@csrf_exempt
@require_POST
def import_campaigns(request):
    """Leitura de campanhas do Backstage (passo 3.4), enviada pelo Claude junto com a leitura diária.

        POST /api/importacao/campanhas/
        Authorization: Bearer <a mesma chave da leitura diária>
        Content-Type: application/json   (formato em engage/campaigns.py:receive_reading e na tela Importar dados)
    """
    import json

    from core.models import AuditLog
    from core.rls import system_context
    from engage import campaigns

    kind, _, token = request.headers.get("Authorization", "").partition(" ")
    key = port.key_for_token(token) if kind.lower() == "bearer" else None
    if key is None:
        return _fail(401, "Chave inválida ou cancelada. Peça às sócias uma chave nova em Importar dados.")
    if len(request.body) > MAX_JSON_BYTES:
        return _fail(413, "Leitura grande demais para a tela de campanhas do Backstage.")
    try:
        payload = json.loads(request.body.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        return _fail(400, "Envie a leitura em JSON (UTF-8).")
    try:
        with system_context():
            counts = campaigns.receive_reading(key.agency, payload)
            AuditLog.objects.create(agency=key.agency, action="leitura_de_campanhas", target="campanhas", detail=counts)
            if counts["campanhas_novas"]:
                n, w = counts["campanhas_novas"], counts["para_aprovar"]
                body = f"{n} campanha{'s' if n > 1 else ''} nova{'s' if n > 1 else ''}."
                if w:  # passo 4.5: as da plataforma esperam avaliação (desde 23/11, a gestora no Dashboard ou uma sócia)
                    body += (f" {w} espera{'m' if w > 1 else ''} avaliação: no Dashboard (quadro “Campanhas novas para avaliar”)"
                             " ou no Painel das sócias.")
                else:
                    body += " Escolha quais são foco em Campanhas."
                port._notify(key.agency, "Campanhas novas lidas do Backstage", body, "/gestao/#campanhas-novas" if w else "/gestao/campanhas/")
    except campaigns.ReadingError as e:
        return _fail(422, str(e))
    except Exception:
        logger.exception("Porta de campanhas: erro ao gravar a leitura")
        return _fail(500, "Erro interno ao gravar a leitura de campanhas. Nada foi alterado.")
    return _json({"ok": True, "situacao": "gravado", "mensagem": "Leitura de campanhas gravada.", **counts}, 200)


@require_GET
def campaigns_pending(request):
    """O que falta a leitura de campanhas preencher (pedido de 26/11/2026), para buscar no Backstage só isso.

        GET /api/importacao/campanhas/pendentes/
        Authorization: Bearer <a mesma chave da leitura diária>
    """
    from core.rls import system_context
    from engage import campaigns

    kind, _, token = request.headers.get("Authorization", "").partition(" ")
    key = port.key_for_token(token) if kind.lower() == "bearer" else None
    if key is None:
        return _fail(401, "Chave inválida ou cancelada. Peça às sócias uma chave nova em Importar dados.")
    with system_context():
        data = campaigns.pending(key.agency)
    return _json({"ok": True, **data}, 200)


@csrf_exempt
def leads(request):
    """Leads de recrutamento (16/12/2026; regras em crm/leads.py), com a mesma chave da leitura diária.

        POST /api/importacao/leads/   {"leads": [...]}   → criados, atualizados, reabertos, origem_mantida, erros
        GET  /api/importacao/leads/?desde=AAAA-MM-DD&canal_origem=julia&situacao=livre   (filtros opcionais)

    O telefone e as observações nunca saem por aqui, e o conteúdo dos leads não vai para o log (dado pessoal).
    """
    import datetime as dt
    import json

    from core.models import AuditLog
    from core.rls import system_context
    from crm import leads as L

    if request.method not in ("GET", "POST"):
        return _fail(405, "Use GET ou POST.")
    kind, _, token = request.headers.get("Authorization", "").partition(" ")
    key = port.key_for_token(token) if kind.lower() == "bearer" else None
    if key is None:
        return _fail(401, "Chave inválida ou cancelada. Peça às sócias uma chave nova em Importar dados.")
    if request.method == "GET":
        try:
            desde = dt.date.fromisoformat(request.GET["desde"]) if request.GET.get("desde") else None
        except ValueError:
            return _fail(400, "“desde” precisa ser uma data AAAA-MM-DD.")
        situacao = request.GET.get("situacao") or None
        if situacao and situacao not in L.SITUATION_LABEL:
            return _fail(400, "“situacao” vale em_atendimento, livre, agenciado ou bloqueado.")
        with system_context():
            data = L.read_for_routine(key.agency, desde=desde, canal=request.GET.get("canal_origem") or None, situacao=situacao)
        return _json({"ok": True, "leads": data}, 200)
    if len(request.body) > MAX_JSON_BYTES:
        return _fail(413, "Envio grande demais. Mande os leads em partes.")
    try:
        payload = json.loads(request.body.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        return _fail(400, "Envie os leads em JSON (UTF-8).")
    try:
        with system_context():
            out = L.receive_from_routine(key.agency, payload)
            AuditLog.objects.create(agency=key.agency, action="leads_da_rotina", target="leads",
                                    detail={k: len(v) for k, v in out.items()})  # só as contagens: sem @ nem telefone
    except L.LeadError as e:
        return _fail(422, str(e))
    except Exception:
        logger.exception("Porta de leads: erro ao gravar")
        return _fail(500, "Erro interno ao gravar os leads.")
    return _json({"ok": True, **out}, 200)


def _key(request):
    kind, _, token = request.headers.get("Authorization", "").partition(" ")
    return port.key_for_token(token) if kind.lower() == "bearer" else None


def _body(request):
    import json

    if len(request.body) > MAX_JSON_BYTES:
        raise ValueError("Envio grande demais. Mande em partes.")
    try:
        return json.loads(request.body.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("Envie em JSON (UTF-8).")


@csrf_exempt
def invites(request):
    """Convites de agência (seção 4 dos leads; regras em crm/invites.py), com a mesma chave da leitura diária.

        POST /api/importacao/convites/   {"convites": [{"usuario", "canal_origem", "recebido_em"}]}  (pedido de convite;
                                         um "codigo", se vier, é ignorado: o app não guarda o código)
                                         → criados, mantidos, erros
        GET  /api/importacao/convites/?status=enviado&avisado=false   → usuario, status, enviado_em, avisado
    """
    from core.models import AuditLog
    from core.rls import system_context
    from crm import invites as I
    from crm.leads import LeadError

    if request.method not in ("GET", "POST"):
        return _fail(405, "Use GET ou POST.")
    key = _key(request)
    if key is None:
        return _fail(401, "Chave inválida ou cancelada. Peça às sócias uma chave nova em Importar dados.")
    if request.method == "GET":
        status = request.GET.get("status") or None
        if status and status not in I.STATUS_LABEL:
            return _fail(400, "“status” vale a_enviar, enviado ou recusado.")
        raw = (request.GET.get("avisado") or "").lower()
        if raw not in ("", "true", "false"):
            return _fail(400, "“avisado” vale true ou false.")
        with system_context():
            data = I.read_for_routine(key.agency, status=status, avisado={"true": True, "false": False}.get(raw))
        return _json({"ok": True, "convites": data}, 200)
    try:
        payload = _body(request)
    except ValueError as e:
        return _fail(400, str(e))
    try:
        with system_context():
            out = I.receive_from_routine(key.agency, payload)
            AuditLog.objects.create(agency=key.agency, action="convites_da_rotina", target="convites",
                                    detail={k: len(v) for k, v in out.items()})  # só as contagens: sem @ nem código
    except LeadError as e:
        return _fail(422, str(e))
    except Exception:
        logger.exception("Porta de convites: erro ao gravar")
        return _fail(500, "Erro interno ao gravar os convites.")
    return _json({"ok": True, **out}, 200)


@csrf_exempt
@require_POST
def invites_notified(request):
    """POST /api/importacao/convites/avisado/  {"usuarios": ["@..."]}: a rotina avisou o criador no chat."""
    from core.rls import system_context
    from crm import invites as I
    from crm.leads import LeadError

    key = _key(request)
    if key is None:
        return _fail(401, "Chave inválida ou cancelada. Peça às sócias uma chave nova em Importar dados.")
    try:
        payload = _body(request)
    except ValueError as e:
        return _fail(400, str(e))
    try:
        with system_context():
            out = I.mark_notified(key.agency, payload.get("usuarios") if isinstance(payload, dict) else None)
    except LeadError as e:
        return _fail(422, str(e))
    return _json({"ok": True, **out}, 200)


def _recruitment_port(request, receive, action):
    """As 5 portas do recrutamento (etapa 2, 21/12/2026; regras em crm/recruitment.py): mesma chave da leitura
    diária, mesmo estilo de resposta. No registro de ações vão só as contagens (sem @, ID ou valores)."""
    from core.models import AuditLog
    from core.rls import system_context
    from crm.leads import LeadError

    key = _key(request)
    if key is None:
        return _fail(401, "Chave inválida ou cancelada. Peça às sócias uma chave nova em Importar dados.")
    try:
        payload = _body(request)
    except ValueError as e:
        return _fail(400, str(e))
    try:
        with system_context():
            out = receive(key.agency, payload)
            AuditLog.objects.create(agency=key.agency, action=action, target="recrutamento",
                                    detail={k: len(v) for k, v in out.items()})
    except LeadError as e:
        return _fail(422, str(e))
    except Exception:
        logger.exception("Porta do recrutamento (%s): erro ao gravar", action)
        return _fail(500, "Erro interno ao gravar.")
    return _json({"ok": True, **out}, 200)


@csrf_exempt
@require_POST
def recruits_month(request):
    """POST /api/importacao/recrutas_mes/  {"mes": "AAAA-MM", "criadores": [...]}"""
    from crm import recruitment as R

    return _recruitment_port(request, R.receive_recruits, "recrutas_mes")


@csrf_exempt
@require_POST
def creator_activity(request):
    """POST /api/importacao/atividade_criador/  {"mes": "AAAA-MM", "avaliados": [...]}"""
    from crm import recruitment as R

    return _recruitment_port(request, R.receive_evaluations, "atividade_criador")


@csrf_exempt
@require_POST
def backstage_invites(request):
    """POST /api/importacao/convites_backstage/  {"convites": [...]}"""
    from crm import recruitment as R

    return _recruitment_port(request, R.receive_backstage_invites, "convites_backstage")


@csrf_exempt
@require_POST
def julia_funnel(request):
    """POST /api/importacao/funil_julia/  {"dias": [...]}"""
    from crm import recruitment as R

    return _recruitment_port(request, R.receive_julia, "funil_julia")


@csrf_exempt
@require_POST
def closing_history(request):
    """POST /api/importacao/fechamentos_historicos/  {"fechamentos": [...]}"""
    from crm import recruitment as R

    return _recruitment_port(request, R.receive_history, "fechamentos_historicos")
