# Status, custos, riscos e próximos passos

Situação em 18/11/2026: MVP construído; passos 1 a 3 da visão feitos em 11/11; mapeamento do app contra a visão final feito em 14/11; etapa 2 com os passos 2.1 a 2.7 feitos; etapa 3 (app do criador) começada em 15/11, com os passos 3.1 e 3.2 feitos (aguardando aprovação). Falta publicar e fazer o piloto com dados reais.

> **22/12/2026: Campanhas da Agência (feito no computador, falta a aprovação e o Push da Mariana).** Problema: a rotina lia as campanhas da plataforma, mas as da aba "Campanhas dirigidas pela Agência" › Gestão da campanha chegavam sem os criadores (21/12: 8 campanhas, nenhum criador) ou nem chegavam (22/12). Sem a lista, o app entende que ninguém da Hera participa, e a gestão acabava cadastrando de novo no app. Decisões da Mariana (22/12): A, B e C, com foco sempre ligado.
> - **A, a rotina:** o item 4 das instruções (Importar dados › Leitura automática) agora manda entrar em "Informações da campanha" de cada Campanha da Agência, todo dia, inclusive as encerradas nos últimos 45 dias, e ler os detalhes e os criadores cadastrados (encerrada = situação "encerrada"). O trecho para colar na rotina está em `HERA\creator-hub\Instrucoes_Rotina_Campanhas_da_Agencia.md` (não precisa gerar chave nova).
> - **B, a classificação:** `Campaign.is_hera` e `origin_label` (aba "agencia" ou cadastrada no app = "Campanha da Hera"; as outras do Backstage = "Campanha do TikTok"). Na gestão, "Lidas do Backstage" fica dividida em **Campanhas da Agência** e **Campanhas do TikTok** (linha em `templates/gestao/_campaign_read_row.html`, com "N participaram" para encerradas), e a Campanha da Agência ativa vira a caixinha do topo. No app do criador, selo "💜 Campanha da Hera" ou "Campanha do TikTok" em cada card (`templates/streamer/_campaign_origin.html`: lista, campanha do momento, página da campanha; texto no calendário e nas encerradas) e no aviso do sininho ("Campanha nova da Hera para você: ..."). O nome da aba no banco passou a "Campanha da Agência".
> - **C, o foco:** a Campanha da Agência entra com foco ligado e sem avaliação (`receive_reading`); a migração `engage/0039` liga o foco nas que já chegaram. Se a gestão tirar do foco ou marcar "não oferecer", a leitura não volta atrás.
> - **Gestora parceira:** por padrão não vê as Campanhas da Agência (são internas da Hera), nem na tela, nem nas listas de acompanhamento, nem pelo endereço da campanha. **Liberação campanha por campanha** (decisão da Mariana, 22/12): na tela Campanhas, na linha de cada Campanha da Agência, a sócia clica em "Liberar para Impulse" / "Liberar para Lunow" (aparecem só os grupos com gestora parceira; clicar de novo tira). `Campaign.partner_viewers`, migração `engage/0040`; regra em `core.access.sees_campaign`. A gestora daquele grupo vê só as liberadas, só para ler; as cadastradas à mão no app continuam fora. A caixinha geral por grupo, feita antes no mesmo dia, foi tirada a pedido dela (migrações `core/0026` e `core/0027`, nunca publicada sozinha).
> - **Encerradas e prêmios** (decisões da Mariana, 22/12: 60 dias, faixa premiada com um clique, tipo "Outro"):
>   - **Limpeza:** a rotina diária apaga a campanha encerrada há mais de 60 dias, com participantes, posições e progresso (`engage.campaigns.delete_old_ended`, `KEEP_ENDED_DAYS`). Os prêmios ficam (`crm.Award`), com o nome da campanha em texto: é o histórico do que cada criador ganhou. A leitura ignora campanha encerrada há mais de 60 dias (`antigas_ignoradas` na resposta), senão ela voltaria.
>   - **Faixa premiada:** em Premiações, quadro "Na faixa premiada, sem prêmio registrado" (`engage.campaigns.prize_zone`): Campanhas da Agência encerradas, quem ficou até o "premia até" pela última leitura e ainda não tem prêmio daquela campanha. A gestão escolhe o tipo, o valor e clica "Registrar": vai para a aprovação das sócias, como na ficha. Só as da Agência (o prêmio do TikTok vem do TikTok); precisa do "premia até" preenchido.
>   - **Tipo "Outro (brinde, produto)":** o "o que ganhou" descreve o prêmio; valor opcional (entra em "Custo por campanha", coluna Outros); a fila traz "Entregar prêmio" e a gestão marca "Entregue em" na ficha (migração `crm/0037`). Prêmio fora do app (campanha rápida, combinado) continua pelo formulário da ficha, escrevendo o nome da campanha.
> - **Testes:** `tests/test_campanhas.py` (novo: `test_campanha_da_agencia_entra_com_foco_e_o_criador_ve_que_e_da_hera`), `tests/test_gestora_parceira.py`, `tests/test_sobre_mim_e_lembretes.py`, `tests/test_campanhas_limpeza_e_faixa.py` (novo).
> - **Depois do Push:** colar o trecho novo na rotina e pedir uma leitura com as Campanhas da Agência encerradas (Novatos Decolando) para conferir a tela Campanhas.
>
> **22/12/2026: menu da gestão por pastas (falta Push).** O menu tinha cerca de 30 itens. Agora os painéis ficam em destaque no topo: para as sócias, **Painel das sócias** primeiro (é onde elas entram no login e o logo leva para ele), depois **Painel de Gestão** (o antigo "Painel"); para a gestão, Painel de Gestão primeiro. O resto fica em pastas que abrem ao clicar (`<details>` em `templates/gestao/base.html`): Recrutamento, Criadores, Campanhas e prêmios, Formação, Relatórios (link solto, ficou com um item só) e Administração. A pasta da página aberta já vem aberta (filtro `nav_group` em `web/templatetags/hera.py`); os avisos de leads novos e convites aparecem também no nome da pasta Recrutamento. Quem vê cada página não mudou; o menu da recrutadora ficou como era. Teste: `tests/test_menu_pastas.py`.
>
> **18/11/2026: próximos passos pausados para publicar.** A Mariana pediu para publicar o que já existe, para a gestão começar o teste com dados reais enquanto o app do criador é terminado. O passo a passo está em `docs/COMO_RODAR_E_PUBLICAR.md` (parte B para publicar, parte C para o teste da gestão). Na preparação foi corrigido um defeito que só aparecia em produção: quem tinha papel de sócia ou Conteúdo ficava sem acesso a Configurações e cadastros (`core/apps.py`, teste em `tests/test_publicacao.py`). Durante o teste, nenhum criador recebe código de acesso, e só se envia versão nova ao GitHub quando os testes passam.
>
> **21/12/2026: teste do 1:1 corrigido (falta Push).** `tests/test_um_a_um_pelo_app.py:test_fila_link_do_meet_ate_o_enviei_e_vespera` falhava desde 10/12: o agendamento do teste nascia com a data real, e o "Enviei" simulado (09/12) ficava antes dele (`crm/meetings.py` só aceita o "Enviei" depois da marcação, o que está certo). O teste agora põe a marcação na segunda simulada. O app não mudou.
>
> **21/12/2026: etapa 5 publicada.** O "Script e boas práticas de recrutamento Hera" foi cadastrado pelo Chrome no app no ar como primeiro material (versão 1) e conferido na tela. **Ajuste de nomes pedido pela Mariana (falta Push):** "Receptivo" passa a "Recrutamento receptivo (leads recebidos com telefone)" na performance e no cartão do Painel das sócias (no gráfico, os rótulos curtos Receptivo, Ativo, Indicação); no script (arquivo e material no ar), "busca própria" virou "recrutamento ativo" e o lead da conta oficial e da Julia virou "lead do recrutamento receptivo (recebido com telefone)".
>
> **21/12/2026: área de recrutamento, etapa 5: Meu painel e a biblioteca de materiais (publicado em 21/12).**
> - **Meu painel** (`/gestao/meu-painel/?mes=AAAA-MM`, só recrutadora; `crm/my_panel.py`, que roda como sistema dentro do serviço e filtra pela recrutadora logada): recrutas do mês pelo e-mail de convite dela (1ª LIVE, LIVEs, dias válidos, graduou sim ou não; **sem diamantes**, decisão da Mariana), a comissão 1 em andamento com a faixa em texto de fato, qualificados e graduações, a **prévia** da remuneração só no mês aberto ("estimativa"), mês passado sem OK = "em conferência pela Hera", os indicadores dela ao lado das referências do Manual, um resumo dos leads e **Meus demonstrativos** (a tela antiga `/gestao/meus-demonstrativos/` leva ao painel; o PDF continua no mesmo endereço). Sem números da outra recrutadora.
> - **Biblioteca** (`/gestao/materiais/`, recrutadoras e sócias; `crm/library.py`): as sócias cadastram em Configurações → Materiais das recrutadoras (texto simples, formatado na tela pela biblioteca `Markdown==3.7`, nova em `requirements.txt`; HTML escrito à mão é escapado), com "Publicar como versão nova" (a versão sobe e a data vira a de hoje); a recrutadora vê "versão nova" e o contador no menu até abrir (`MaterialRead`); cada mensagem (citação com >) tem o botão **Copiar**; arquivado some; página com `noindex` e sem cache; sem botão de baixar. Migrações `crm/0036` e `web/0033` (RLS: material lido por sócia e recrutadora, gravado só pela sócia; o "já li" de cada uma é dela).
> - **Menu:** a recrutadora tem Meus leads, Leads livres, Meu painel e Materiais; as sócias, "Materiais das recrutadoras".
> - **Conferido no servidor local:** o script formatado (títulos, tabelas, mensagens em destaque com Copiar) e o Meu painel. O material de teste ficou só no banco local.
> - **Testes:** `tests/test_meu_painel_biblioteca.py` (6).
> - **Depois do Push:** cadastrar o "Script e boas práticas de recrutamento Hera" em Configurações → Materiais das recrutadoras (copiar o texto do arquivo da pasta da área de recrutamento).
>
> **21/12/2026: área de recrutamento, etapa 4: performance das recrutadoras (publicado em 21/12).** Tela `/gestao/performance/` (só sócias; `crm/performance.py`, `web/views_closing.py:performance`, `templates/gestao/performance.html`), sem tabela nova.
> - **Origens** (decisão da Mariana): **Receptivo** (conta oficial e Julia, os canais da rotina), **Recrutamento ativo** (conta de TikTok da recrutadora, Instagram, outro), **Indicação** à parte, **Sem lead no app** e **Outras origens** (parceiras e Ana, linha à parte). A origem de um recruta vem do lead no app (pelo ID do criador ou pelo @).
> - **Blocos:** por recrutadora (recrutas pelo e-mail de convite, por origem, 1ª LIVE, qualificados, graduados, remuneração prevista do mês aberto); indicadores ao lado das referências (leads por semana, conversão de lead em recruta em até 30 dias, por coorte, "em andamento" no período recente; 1ª LIVE em até 3 dias pela base de criadores; taxa de qualificados de 14 dias pelo Gerente do Backstage, da agência e de cada uma; retenção = qualificado com pelo menos 1 dia válido no mês seguinte; horas até o 1º contato); recrutadora × origem com o funil completo, dias até a entrada e saídas em 30 dias (convites do Backstage); gráfico semanal da conversão a partir do lead com WhatsApp por origem, com a referência de 30%, todas as semanas do período e a tabela ao lado (paleta validada: azul, laranja, aqua, com rótulo direto porque o aqua tem contraste baixo no creme); o funil da Julia ao lado (só com os contadores); funil por recrutadora; andamento dos leads (Novo há mais de 24h, próximo contato vencido, livres e assumidos, parados agora). Ordem fixa por nome, sem ranking; sem telefone, código nem observação.
> - **Referências** em Configurações da agência (migração `core/0025`): leads por semana 70, conversão 30%, janela de 30 dias, 1ª LIVE em 3 dias 50%, qualificados 30%, retenção com 1 dia válido.
> - **Planilha da performance** (`/gestao/performance/planilha/`, Excel, uma aba por bloco) e **cartão no Painel das sócias** ("Recrutamento dos últimos 7 dias": recrutas por recrutadora e origem, leads novos, qualificados do mês, leads livres parados e recrutas esperando a confirmação das sócias).
> - **Decisão pequena:** para medir a graduação antes da primeira regra das comissões (12/2026), a performance usa a primeira regra (80 mil num mês, 90 dias).
> - **Conferido no servidor local** (dados de demonstração): gráfico, legenda, semanas vazias e funis. Testes: `tests/test_performance_recrutadoras.py` (4).
>
> **21/12/2026, no ar: etapas 1 a 3 do recrutamento publicadas** (o primeiro Push não levou nada porque faltava o commit no GitHub Desktop; o segundo deu certo). Cadastrado pelo Chrome no app no ar: 5 agentes do Backstage (Fernanda "Fe Sou", Adrielly "Adrielly Borba", conta principal "Agência Hera", Ana Matos e Biancca como outras origens; Impulse e Lunow esperam o e-mail exato), as 5 comissões já pagas antes do app e a ficha mínima dos 2 contratos (vínculo, nome no demonstrativo, início, fixo; sem texto de contrato nem cláusulas, por escolha da Mariana: o PDF usa a frase padrão de pagamento). Os aditivos com a regra nova estão sendo assinados (retorno até o fim da semana de 21/12): depois, marcar "aditivos assinados" na regra de 12/2026. **Ajuste depois de ver a tela no ar (falta Push):** os meses antes da primeira regra das comissões (`crm.closing.first_month`, 12/2026 na Hera) não aparecem para o OK nem no histórico do app (novembro aparecia "aguardando o OK" com "não há regra"); o filtro de ano mostrava "2.026". Teste novo em `tests/test_fechamento_recrutadoras.py` (19). Publicado em 21/12 e conferido no ar: o histórico mostra só 12/2026 em diante. A Mariana colou as instruções da rotina (versão 2) no Claude em 21/12.
>
> **21/12/2026: área de recrutamento, etapa 3: fechamento mensal das recrutadoras (publicado em 21/12).** Regras do arquivo `Regras_Fechamento_Recrutadoras_Hera.md`; cálculo em `crm/closing.py`; PDF em `crm/statement_pdf.py`; telas em `web/views_closing.py`. Escolhas dela: PDF de verdade (biblioteca nova `reportlab==4.2.5` em `requirements.txt`, grátis); correção depois do OK sempre como compensação no mês seguinte; OK de uma sócia; o RPA continua fora do app (ela confere com a By Brasil); sem CPF.
> - **Cadastros** (Configurações, só sócias): `RecruiterContract` (vínculo MEI ou RPA, nome no demonstrativo, texto do contrato, início para pagamento, fixo, condições de pagamento uma por linha, ISS ligado ou não, base de INSS de outras fontes), `CommissionRule` (versão por mês; a de 12/2026 vem carregada, `aditivo_signed` falso porque os aditivos ainda não foram assinados; versão nova sem "aditivos assinados" é recusada no formulário) e `TaxYear` (INSS e IRRF por ano; 2026 carregado com a redução da Lei 15.270). Migrações `crm/0032` e `crm/0033` (carga), RLS em `web/0031`. Razão social e CNPJ do rodapé: os de Configurações da agência (`legal_name`, `cnpj`, os mesmos dos recibos).
> - **Cálculo** (`compute`): fixo proporcional no 1º mês; C1 = recrutas dela (pelo e-mail de convite) que entraram no mês em UTC e fizeram LIVE no mês, faixa marginal, ordem da 1ª LIVE; C2 = avaliados do mês com Qualificado e Gerente = ela (Gerente da conta principal ou sem dono: vale a confirmação das sócias; sem confirmação trava o OK); C3 = 80 mil num mês que começa dentro dos 90 dias (dia da entrada = 1º dia, mês inteiro, a mesma conta do troféu); C2 e C3 uma vez por criador pelo ID (`paid_ids`: linhas de meses fechados ou pagos, inclusive o histórico); ajustes das sócias (`ClosingAdjustment`: valor, percentual sobre o subtotal, C2 ou C3 manual com o ID, sempre com motivo); compensação de meses com OK que mudaram depois, no primeiro mês seguinte sem OK (`compensations`, linhas com `compensates_month`); retenções do RPA arredondadas por etapa.
> - **Fluxo:** mês corrente "aberto"; do dia 2 do mês seguinte, "aguardando o OK" (cartão no Painel das sócias, com PDF e "Conferir e dar o OK"; pendências travam o OK); o OK (`approve`) grava o retrato imutável (`RecruiterClosing.snapshot`) e as linhas; "pago" com data e nº do RPA ou NF; o cartão continua até todas estarem pagas (destaque do dia 18). Mês pago fora do app (histórico) só aparece com os valores.
> - **Telas:** Fechamento das recrutadoras (`/gestao/fechamento/`: o mês que fechou, histórico com filtro por recrutadora e ano), o mês de cada uma (`/gestao/fechamento/<id>/<AAAA-MM>/`: prévia, ajustes, OK, pago, PDF e CSV) e, para a recrutadora, **Meus demonstrativos** (`/gestao/meus-demonstrativos/`: só os meses dela com o OK, PDF; `crm.closing.my_statements` roda como sistema dentro do serviço e filtra por ela).
> - **PDF** no molde dos de novembro (faixa rosa e turquesa, tabelas azul-marinho, caixa rosa do total, rodapé com a razão social, o CNPJ e a página; † da conta principal; "PRÉVIA" na faixa antes do OK). Exemplos com dados inventados em `HERA\creator-hub\Hera hub - area recrutamento\Exemplo demonstrativo ... (dados inventados).pdf`.
> - **Testes:** `tests/test_fechamento_recrutadoras.py` (16): faixas (N = 14, 15, 19, 30, 35, 50), UTC, Adrielly nov/26 (líquido R$ 447,96), exemplo de R$ 128 e R$ 628, MEI sem retenção, C2 pelo selo e pelo Gerente, C3 sem soma e com o mês inteiro, OK imutável e compensação, uma vez por criador mesmo trocando de @, histórico pago, transição com C2 manual, percentual, OK travado, regra sem aditivo, PDF e quem vê.
> - **Depois do Push:** em Configurações, cadastrar os 2 contratos (Fernanda: MEI, início 10/08/2026; Adrielly: RPA, início 05/11/2026; nome no demonstrativo, texto do contrato e as condições de pagamento com as cláusulas de cada contrato) e conferir a razão social e o CNPJ em Configurações da agência; no fechamento de dezembro, lançar a transição da Fernanda (4 × comissão 2 manual com o ID, motivo "transição: avaliação de novembro").
> - **Falta:** etapa 4 (performance) e etapa 5 (Meu painel e biblioteca).
> - **Ajustes do mesmo dia (pedidos da Mariana):** (1) **os fechamentos antigos (ago a nov/2026) ficam fora do app**, como foram pagos (a porta `fechamentos_historicos` continua existindo, mas a rotina não envia). Para não pagar de novo quem já recebeu, a lista **Comissões já pagas antes do app** (`PaidBeforeApp`, Configurações, só sócias; o ID é achado pelo @ na base de criadores, atual ou antigo, `find_creator_id`; RLS em `web/migrations/0032`) entra em `paid_ids`. A lista mínima: Fernanda, comissão 2 de _46.r0cha, khetlenmarinho, karinafreitas1121 e lys.beth_ (entraram depois de 19/11, avaliados em dezembro); Adrielly, comissão 3 de biancaester01 (ainda na janela até fevereiro; decisão da Mariana: o pagamento de novembro fica como foi, sem correção, e uma nova marca de 80 mil não paga de novo). (2) **Excluir uma comissão no mês** (`ClosingAdjustment` "excluir_primeira_live", "excluir_ativo", "excluir_graduacao", migração `crm/0035`): o criador sai daquela comissão só naquele mês, com o motivo no demonstrativo e no PDF (ex.: os 80 mil completados pela agência). Ajuste e exclusão aceitam o @ (o ID vem dos dados do mês ou da base). Testes: 18 em `tests/test_fechamento_recrutadoras.py`. (3) Instruções da rotina (`Instrucoes_Rotina_Recrutamento.md`, versão 2): endereço `hera-hub-production.up.railway.app` (a rede da rotina não alcança o app.agenciahera.live), sem os fechamentos antigos, funil da Julia opcional.
>
> **21/12/2026: área de recrutamento, etapa 2: de quem é cada recruta e os dados do Backstage (feito no computador, falta a aprovação e o Push da Mariana).** Fonte das regras: `HERA\creator-hub\Hera hub - area recrutamento\Regras_Fechamento_Recrutadoras_Hera.md` (vale acima do prompt). Regras em `crm/recruitment.py`.
> - **Tabela de agentes** (`RecruiterAgent`, Configurações → Agentes do Backstage, só sócias): e-mail de quem convida (InvitationInitiator), nome de Gerente (tela Atividade do criador) e tipo: recrutadora (com o login dela), conta principal (as sócias confirmam cada recruta) ou outra origem (não conta). Os e-mails são cadastrados pela tela, nunca no código. Ao salvar ou apagar, os recrutas não confirmados à mão são recalculados (`reapply_agents`).
> - **De quem é cada recruta** (`RecruitAttribution`, um por ID do Backstage): automático pelo e-mail; conta principal = "a confirmar"; e-mail fora da tabela = "agente não mapeado"; outra origem = "não é de recrutadora". O que as sócias confirmam (`by_partners`) a importação não muda; "Desfazer" volta para a regra do e-mail. **Decisão da Mariana (21/12):** a "recrutadora" da ficha do criador (`Creator.recruited_by`, que recebe os avisos do onboarding) é preenchida pelo Backstage só quando está vazia; se for diferente, a tela mostra "conferir".
> - **5 portas** (mesma chave, só POST; `web/views_api.py:_recruitment_port`; no registro de ações só as contagens): `recrutas_mes` (`RecruitMonth`, chave ID + mês; entrada em UTC; devolve `a_confirmar` e `agentes_nao_mapeados`), `atividade_criador` (`CreatorEvaluation`, chave ID + mês; "qualificado" do Backstage, o app não recalcula; devolve `gerentes_nao_mapeados`), `convites_backstage` (`BackstageInvite`, chave @ + data do convite; reenvio sem ID não apaga o ID), `funil_julia` (`JuliaFunnelDay`, chave data) e `fechamentos_historicos` (`RecruiterClosing` com `source="historico"` + `RecruiterClosingLine`; chave recrutadora + mês; reenvio troca as linhas; mês do app volta em `conflitos`; linha de comissão 2 ou 3 sem ID entra e volta em `sem_id`). Comissões 2 e 3 já pagas: `paid_ids` (linhas de meses fechados ou pagos, pelo ID).
> - **Tela Recrutas do Backstage** (`/gestao/recrutas/?mes=AAAA-MM`, só sócias, item novo no menu): para confirmar (conta principal e agente não mapeado, com um botão por recrutadora e "Não é de recrutadora"), e-mails e nomes de Gerente sem dono, recrutas do mês (com LIVEs, dias válidos, diamantes e "conferir"), avaliados do mês (com o Gerente e "conferir" quando o Gerente é outra recrutadora) e meses já pagos com criador sem ID (campo para completar). "Conferir" só mostra: lead no app com outra recrutadora, ficha do criador com outra, Gerente diferente. Mês padrão: do dia 1 ao 10, o mês que fechou.
> - **Banco:** migrações `crm/0031` (8 tabelas; `RecruiterClosing` e as linhas já servem à etapa 3) e `web/0030` (RLS: só sócia e sistema leem e gravam as 8 tabelas).
> - **Testes:** `tests/test_recrutamento_backstage.py` (13).
> - **Depois do Push:** cadastrar em Configurações → Agentes do Backstage os agentes reais (e-mail e nome de Gerente da Fernanda e da Adrielly, a conta principal e as outras origens); ligar a rotina nas 5 portas (formatos no prompt, versão 4) e mandar uma vez os meses pagos de ago a nov/26.
> - **Falta:** etapa 3 (cálculo do fechamento, OK das sócias no dia 2 e o PDF).
>
> **21/12/2026: área de recrutamento, etapa extra: arquivo, planilha do mês e limpeza dos dados (feito no computador, falta a aprovação e o Push da Mariana).** Pedido dela depois da etapa 1 ("o lead livre vai se acumulando"; "não quero usar o app como banco de dados, e sim como entrada de dados, e exportar sempre que precisar"). Escolhas dela: planilha num arquivo só com 3 abas; 30 dias; limpeza já.
> - **Arquivo:** lead livre há mais de 30 dias (`AgencySettings.lead_free_visible_days`, migração `core/0024`) sai de Leads livres e de Meus leads da recrutadora (`crm/leads.py:is_archived`, `decorate`, `mine`, `free_leads`). As sócias veem em **Arquivo** (`/gestao/leads/livres/?arquivo=1`; a recrutadora recebe 404). Nada muda no lead: cadastrar o mesmo @ mostra o histórico e deixa assumir, e a rotina ainda reabre.
> - **Planilha do mês** (`export_workbook`, `/gestao/leads/exportar/planilha/?mes=AAAA-MM` ou `?mes=tudo`, só sócias): um .xlsx com as abas **Leads** (com WhatsApp), **Atendimentos** (cada tentativa, com o 1º contato e as horas até ele) e **Histórico** (eventos e observações, com data e quem fez), o @ em todas, cabeçalho rosa, filtro e primeira linha fixa. No mês entram os atendimentos que contaram em algum dia do mês (o atendimento aberto e parado conta até o dia em que ficou livre ou bloqueado), o histórico do mês e os leads que aparecem neles ou chegaram no mês. Na tela: Painel dos leads → "Planilha dos leads"; e, do dia 2 ao 10, um cartão no Painel das sócias com o mês que fechou. O arquivo vai para o computador de quem baixa; o app não guarda cópia. A exportação CSV antiga (`/gestao/leads/exportar/`) continua, sem botão na tela.
> - **Limpeza** (`anonymize_stale`, na rotina diária): lead livre ou bloqueado, que não virou criador, parado há 365 dias (`lead_anonymize_after_days`) perde telefone, observações, nome, motivo do potencial e os textos da conversa (resumo, qualificação, melhor horário, próximo passo, detalhe da origem). Ficam o @, o canal, as datas e o status. Grava `Lead.anonymized_on` (migração `crm/0030`) e o evento "Dados pessoais apagados"; a ficha e o Arquivo mostram a data. "Parado" = último atendimento, status, atividade, histórico ou observação; a análise de perfil reenviada pela rotina não conta.
> - **Decisões pequenas:** (1) o lead bloqueado (não elegível, por exemplo menor de idade) também entra na limpeza; (2) o lead parado sai também de Meus leads de quem atendia, não só de Leads livres; (3) o cartão do Painel das sócias fica do dia 2 ao 10.
> - **Testes:** `tests/test_leads_arquivo.py` (7).
>
> **21/12/2026: área de recrutamento, etapa 1: status "Primeiro contato enviado" (feito no computador, falta a aprovação e o Push da Mariana).** Pedido da Mariana, a partir da pasta `HERA\creator-hub\Hera hub - area recrutamento` (especificação dos leads versão 4, prompt do fechamento versão 4, regras de fechamento das recrutadoras, script). As etapas 2 a 5 (importações do Backstage, fechamento mensal, performance, Meu painel e biblioteca) esperam o pedido dela, uma por vez.
> - **Status novo** `primeiro_contato` ("Primeiro contato enviado"), logo depois de "Novo" (`crm/models.py:LEAD_STATUS`). Protege o lead como "Em conversa": 15 dias desde a última atividade (`free_on` já tratava todo status que não é Novo nem Sem interesse). Aparece sozinho na ficha, no filtro de Meus leads, na exportação e na leitura de volta da rotina.
> - **Primeiro contato** (`LeadAttendance.first_contact_at`, migração `crm/0029`): gravado uma vez, na primeira vez que a recrutadora tira o lead de "Novo", para qualquer status (`crm/leads.py:update_attendance`). A rotina e o agenciado automático do Backstage nunca gravam. A migração preenche os atendimentos antigos pelo histórico: a primeira saída de "Novo" com autora. Sem tabela nova, e o RLS de `crm_leadattendance` continua valendo.
> - **Painel dos leads:** colunas "1º contato" (quantos) e "Tempo até o 1º contato" (média em horas corridas entre o atendimento abrir e o primeiro contato; 48h ou mais aparece em dias) nas 4 tabelas.
> - **Decisões pequenas:** (1) horas corridas, sem descontar a noite (a Mariana sabe; dá para trocar por horário das 9h às 20h); (2) o atendimento "assumido" conta a partir de quando foi assumido; (3) voltar para "Novo" e sair de novo não muda a data.
> - **Testes:** `tests/test_leads_primeiro_contato.py` (5; critério 13 da especificação v4 e a migração). `tests/test_leads.py` ganhou a base `LeadsBase` (mesma preparação, sem repetir os testes). `tests/test_lead_invites.py`: o teste do painel conhece as 2 colunas novas.
> - **Falta:** aprovação da Mariana; Push. "Leads em Novo há mais de 24h" e o tempo por recrutadora ficam na etapa 4 (performance).
>
> **16/12/2026: mensagem de acesso ao app com o passo a passo de instalação (texto aprovado e publicado pela Mariana em 16/12).** Pedido da Mariana: a CONVITE-APP agora explica como deixar o app como ícone no celular (iPhone pelo Safari → Compartilhar → "Adicionar à Tela de Início"; Android pelo Chrome → três pontinhos → "Adicionar à tela inicial" ou "Instalar app"). Texto em `engage/playbook.py`; `engage/migrations/0038` troca no banco só se a mensagem ainda estiver com o texto padrão de 18/11 (se a agência editou pela tela Mensagens, fica como está) e guarda o texto anterior como versão.
>
> **16/12/2026: ícone novo do app (escolhido pela Mariana: opção D; publicado em 16/12, conferido no ar: o `manifest.json` de produção aponta para o ícone novo).** O "H" branco no roxo saiu. Agora é um H dourado, no estilo do logo da Hera Agency, sobre as ondas coloridas do material de marketing (`HERA\Marketing\Design sem nome.png`). Arquivos `static/img/app-icon-192.png` e `app-icon-512.png` (nome novo para o celular e o navegador não ficarem com o antigo), usados em `templates/base.html` e no `manifest.json` (`web/views_streamer.py:manifest`). O logo dentro do site (`logo-hera.png`) não mudou. As 4 opções ficaram em `HERA\Marketing\Icone do app (opcoes)`. Quem já instalou o app no celular pode continuar vendo o ícone antigo por um tempo; no iPhone, só tirando e adicionando de novo à tela de início.
>
> **16/12/2026: leads de recrutamento, seção 4: convites de agência (publicado pela Mariana em 16/12).** Pedido dela no mesmo dia, depois de publicar as seções 1 a 3. **Ajuste no mesmo dia, antes do Push:** a Mariana pediu que **o app não guarde o código do criador** (ele expira em 10 minutos e o controle fica no Backstage) e que **a recrutadora marque "Convite enviado"** na ficha do lead. Ela escolheu manter a tela das sócias, sem código. Como nada tinha sido publicado, as migrações `crm/0028` e `web/0029` foram reescritas (no banco local: desfeitas e aplicadas de novo).
> - **Modelo** `crm.LeadInvite` (migração `crm/0028`): um por @ do TikTok, ligado ao lead pelo @, **sem campo de código**. Status `a_enviar` (pedido da rotina), `enviado`, `recusado`; quem marcou e quando; "criador avisado"; `created_by` vazio = pedido da rotina, preenchido = a recrutadora marcou direto. Regras em `crm/invites.py`.
> - **Segurança no banco** (`web/migrations/0029`): só as sócias e a recrutadora que atende o lead do mesmo @ veem; a recrutadora só grava "enviado" em nome dela (ou desfaz para "a enviar"), não marca recusado nem avisado, e só apaga o registro que ela mesma criou.
> - **Porta** (mesma chave): `POST /api/importacao/convites/` (pedido de convite; criados, mantidos, erros; `codigo` é ignorado se vier), `GET /api/importacao/convites/?status=enviado&avisado=false` (usuario, status, enviado_em, avisado) e `POST /api/importacao/convites/avisado/` com `{"usuarios": [...]}` (`web/views_api.py:invites`, `invites_notified`).
> - **Telas:** na **ficha do lead**, a recrutadora que atende tem o botão **Marcar convite enviado** (e "Desfazer" do que ela marcou), com o lembrete de como preencher o convite (regular, início no dia do envio, 3 anos, Idioma 1 Português, sem benefícios, sem pagamento mensal). **Convites** (`/gestao/leads/convites/`, só sócias; o contador do menu conta os pedidos da rotina não marcados): pedidos da rotina com Enviado / Recusado, e os marcados nos últimos 30 dias com "Desfazer". Quando a sócia marca, a recrutadora do lead recebe aviso; o histórico do lead sempre registra. **Painel dos leads:** a coluna "Convites enviados" conta o atendimento em que o convite foi marcado enviado. A exportação ganhou a coluna "Convite".
> - **Decisões pequenas:** (1) a especificação diz "só para sócia e gerente"; o hub não tem papel de gerente, então a tela Convites ficou **só para as sócias**; (2) reenvio da rotina para um @ que já tem convite não muda nada (`mantidos`); (3) o pedido entra mesmo sem lead no hub; (4) toda mudança de status zera o "avisado"; (5) "Desfazer" de pedido da rotina volta para "a enviar"; de marcação direta da recrutadora, apaga o registro; (6) convite "recusado" a recrutadora não muda (fala com as sócias); (7) a recrutadora não recebe aviso do que ela mesma marcou.
> - **Log:** o `django.request` ficou no nível ERROR (só o erro 500 aparece com o detalhe; 403 e 404 não enchem o log do Railway).
> - **Testes:** `tests/test_lead_invites.py` (8). Bateria inteira: 531, só a falha antiga de data do 1:1 (`test_um_a_um_pelo_app`, data fixa de 10/12). Script `testar_leads_hub.py --convites` contra o servidor local: 5/5 (o script ainda manda `codigo`, que o app ignora; o texto final dele fala em "Convites a enviar", hoje o menu diz "Convites"). As telas não foram olhadas no navegador depois do ajuste, só pelos testes.
> - **Falta:** aprovação da Mariana; Push; ligar a rotina nos endpoints de convites (se ela ainda quiser que a rotina mande pedidos e avise o criador).
>
> **16/12/2026: leads de recrutamento, seções 1 a 3 (publicado pela Mariana em 16/12; a parte "recrutadora só com os leads" foi num segundo Push).** Especificação `HERA\creator-hub\Especificacao_Leads_Hub.md` (versão 3). A seção 4 (fila de convites) fica para a segunda entrega, como ela pediu. Os 3 endpoints de importação de antes não mudaram.
> - **Modelo** (`crm/models.py`, migrações `core/0023`, `crm/0025`–`0027`): `Lead` (um por @, com a análise do perfil), `LeadAttendance` (cada tentativa; no máximo uma aberta; a primeira é a origem inicial), `LeadContact` (telefone, tabela própria), `LeadNote` (observações, nunca se apagam), `LeadEvent` (histórico, inclusive as correções da sócia) e `LeadChannel` (canais de origem, configuráveis em Configurações). Prazos em Configurações da agência (`lead_new_days` 7, `lead_active_days` 15, `lead_no_interest_days` 60, `lead_next_contact_max_days` 30, `lead_warn_days` 3). Identificador da recrutadora (`adrielly`, `fernanda`) em Configurações → Papéis → "identificador nos leads" (`Membership.lead_code`). Regras em `crm/leads.py`.
> - **Segurança no banco** (`web/migrations/0027`): leads e atendimentos só para sócias e recrutadoras; telefone e observações só para a sócia e a recrutadora que atende agora; gestora, analista, financeiro, conteúdo, gestora parceira e criadores não leem nada. O telefone não vai para o registro de ações (`core/middleware.py`) nem para a leitura de volta.
> - **Porta** `GET`/`POST /api/importacao/leads/` (`web/views_api.py:leads`, mesma chave da leitura diária). **Telas** (`web/views_leads.py`, `templates/gestao/lead*.html`): Meus leads (filtros, ordem, selo do potencial, aviso "fica livre em N dias", avisos e contador no menu), Leads livres (sem telefone, Assumir lead), Adicionar lead, detalhe (WhatsApp, histórico, campos da recrutadora), Painel dos leads (só sócias, com período) e exportação CSV (só sócias). Ligação com a base de criadores: a importação do Backstage marca o lead como agenciado (`data/importer.py` → `crm.leads.link_creators`; o "Desfazer" da importação devolve o lead).
> - **Decisões pequenas:** (1) os prazos contam o último dia ("Novo há até 7 dias": o 7º dia ainda protege) e o dia em que um atendimento abre sempre protege, mesmo com prazo 0; (2) "Sem interesse" há menos de 60 dias conta como em atendimento (ninguém assume, a rotina recebe `origem_mantida`); (3) agenciado ou bloqueado reenviado pela rotina volta sempre em `origem_mantida` (só a análise do perfil muda); (4) a rotina não cria lead de quem já era criador da Hera antes do contato (volta em `erros`); se a pessoa entrou depois do contato (leads antigos reenviados), o lead nasce agenciado; a recrutadora não cadastra @ de criador da Hera; (5) a recrutadora pode marcar "Aprovado(a) / agenciado(a)": encerra o atendimento e conta como conversão, e o painel mostra entre parênteses quantos o Backstage já confirmou; (6) "Assumir lead" pede o canal que quem assume vai usar; (7) o dono de um lead livre retoma registrando uma atividade; (8) a sócia "reabre" o bloqueado deixando-o livre; (9) WhatsApp com 55 na frente perde o 55; (10) lead só com @ do Instagram não sai na leitura de volta (a rotina compara pelo @ do TikTok); (11) "Convites enviados" no painel fica "—" até a seção 4; (12) o painel conta os atendimentos que começaram no período.
> - **Recrutadora só com os leads (pedido da Mariana em 16/12, depois de ver as telas):** quem só tem o papel Recrutadora vê apenas Meus leads, Leads livres e Adicionar lead. O menu da gestão só mostra esses itens (`core/context.py:hera_leads_only`, `templates/gestao/base.html`). Qualquer outra tela da gestão aberta pelo endereço volta para Meus leads, e o que ela tentar gravar fora dos leads é recusado (`web/views_gestao.py:staff_required`, `core/access.py:leads_only`). Quem é recrutadora e também tem outro papel (gestora, por exemplo) continua com as telas desse papel. Por isso, **escolha da Mariana:** a recrutadora deixa de cobrir gestora ausente ("Hoje não trabalho"), e só uma sócia cobre (`core.access.COVER_ROLES`, e no banco `web/migrations/0028`, função `hera_covers`). Uma ausência antiga que ainda tenha a recrutadora como cobertura não abre nada para ela. A visão (`docs/hera-app-visao.md`) ainda diz "uma das sócias ou uma recrutadora". A recrutadora também deixa de ver na gestão os criadores que recrutou. Os avisos do onboarding para quem recrutou continuam sendo criados, mas a gestão não tem sininho; isso já era assim antes. Testes: `tests/test_leads.py:test_10c_recrutadora_so_ve_os_leads` e `tests/test_carteiras.py` (cobertura por uma sócia; recrutadora não cobre).
> - **Erro 500 no Painel das sócias em produção (16/12, corrigido e publicado; a Mariana conferiu que abre):** uma campanha avaliada tinha "quem avaliou" vazio (o login de quem avaliou foi apagado; `approved_by` é SET_NULL), e o template quebrava em `{{ x.first_name|default:x.email }}` com `x` vazio (argumento de filtro não aceita vazio). Não tinha relação com os leads. Trocado por `{% firstof ... "—" %}` em `templates/gestao/panel.html`, `creator.html` e `extra_courses.html`; teste `tests/test_acompanhamento_campanhas.py:test_painel_abre_quando_quem_avaliou_foi_apagado`. Antes disso, o erro nem aparecia no log do Railway: `LOGGING` desligava o logger `django.request`; agora `disable_existing_loggers: False` (`config/settings.py`).
> - **Testes:** `tests/test_leads.py` (18: um por critério de aceite de 1 a 11, mais isolamento no banco). Script dela `testar_leads_hub.py` rodado em 16/12 contra o servidor local: automático 20/20, `--preservacao` 8/8 e `--reabertura` 8/8 (os passos de tela feitos pelas próprias telas como `recrutadora@hera.demo`; para a reabertura no mesmo dia, o atendimento do lead2 recuou 1 dia no banco local). No banco local: `recrutadora@hera.demo` com identificador `adrielly` e `recrutadora2@hera.demo` (sem senha) com `fernanda`, e uma chave local nova da porta.
> - **Falta:** aprovação da Mariana; Push; em produção, criar os logins da Adrielly e da Fernanda com o papel Recrutadora e o identificador; ligar a rotina dos leads no endpoint novo; seção 4 (fila de convites). Visto no caminho e não corrigido: o RLS de leitura da marca do grupo parceiro (`web/migrations/0026`, `m.agency_id = agency_id` dentro do EXISTS compara a coluna com ela mesma) vale para qualquer agência; com uma agência só não muda nada hoje. E `tests/test_um_a_um_pelo_app.py:test_fila_link_do_meet_ate_o_enviei_e_vespera` falha desde que a data fixa do teste (10/12) passou, já antes desta entrega.
>
> **03/12/2026: marca do grupo parceiro no app (feito e aprovado pela Mariana em 03/12, pelos prints; publicado em 03/12, Active no Railway, `/gestao/marca/` no ar).** Pedido da Mariana depois da demonstração para as parceiras: a parceira pode pôr o logo dela e mudar a cor do app das streamers do grupo. Como combinado: logo da parceira no topo com "com Hera" ao lado (a marca Hera não some), cor escolhida numa paleta pronta de 9 cores, os textos continuam dizendo "Hera" e a gestão não muda. Quem muda: a gestora parceira (só o grupo dela) ou uma sócia, que também pode "Voltar ao padrão da Hera". Tela nova **Gestão → Marca do app** (`/gestao/marca/`, `web/views_gestao.py:partner_brand_view`, `templates/gestao/partner_brand.html`), com prévia que muda na hora. Regras em `core/branding.py`; tabela `core.PartnerBrand` (migração `core/0022`), com RLS em `web/migrations/0026` (grava só sócia ou gestora parceira daquele grupo; lê quem é da agência). O logo é servido em `/marca/<grupo>/logo.png`. No app: `streamer_required` põe `request.brand` e `templates/streamer/base.html` troca o topo e as variáveis de cor. **Testes:** 7 novos em `tests/test_gestora_parceira.py` (`MarcaDoGrupoTests`); 503 testes ok, 1 pulado. **Conferido** na demonstração local com uma parceira inventada ("Rede Aurora", logo inventado; desfeito depois): prints em `HERA\creator-hub\Prints - marca da parceira (demonstracao)`. **Depois de publicar:** cada gestora parceira entra em Marca do app e envia o logo; o grupo precisa estar com "streamers deste grupo acessam o app" ligado.
>
> **03/12/2026: endereço próprio.** Domínio `agenciahera.live` comprado na Hostinger (o domínio principal fica para o site da agência). O app passa a responder em **https://app.agenciahera.live**: domínio cadastrado no serviço `hera-hub` do Railway (porta 8080), CNAME `app` → `2d17o53c.up.railway.app` e TXT `_railway-verify.app` na Hostinger, e o endereço novo acrescentado em `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS` (nenhuma mudança no código). O endereço antigo continua valendo; o envio do Backstage (`Downloads\Hera_envio\hera_envio_backstage.ps1`) ainda usa o antigo. Conferido em 03/12: o endereço novo abre com cadeado. O link de primeiro acesso das mensagens usa o endereço em que a gestão está aberta (`_msg`, `build_absolute_uri`): quem abrir a gestão por app.agenciahera.live já gera mensagens com o endereço novo.
>
> **18/11/2026: publicado (parte B concluída).** Endereço: https://hera-hub-production.up.railway.app. Projeto Railway `wonderful-creation` com 3 serviços: `Postgres`, `hera-hub` (o app, conexão interna `postgres.railway.internal`, usuário `hera_app`) e `rotina-diaria` (cron `0 9 * * *` UTC = 6h de Brasília, variáveis por referência ao app). Acesso público do banco desligado depois do `criar_admin`. Conta Admin criada e login conferido. Corrigido no caminho: `criar_usuario_banco` falhava no Postgres real (senha como parâmetro `$1` em `CREATE ROLE`; agora usa `psycopg.sql.Literal`). Próximo: parte C (cadastrar a equipe, importar os dados, carteiras).
>
> **18/11/2026: parte C, passos 1 a 5 feitos.** Primeira gestora cadastrada e entrou; outubro completo e novembro (1 a 17) importados sem erro; carteiras divididas; 5 criadores conferidos contra o Backstage. Falta: rotina de importação diária combinada com a equipe; conferir em 19/11 se o serviço `rotina-diaria` rodou às 6h.

> **19/11/2026: publicada a etapa 3** (passos 3.3 a 3.7, commit `0e4435e`). Deploy no Railway com sucesso; as 13 migrações rodaram sem erro (de `core.0012` a `web.0009`). O serviço `rotina-diaria` mostra "Last run succeeded" e a leitura automática do Backstage chegou às 12h30. O Dashboard de produção abriu com o menu novo "Teste do app". Ninguém recebeu código de acesso; a trava do teste está desligada até as sócias configurarem o teste. Avisos do `check --deploy` que já existiam e não impedem o app de ligar: HSTS e redirecionamento para HTTPS (o Railway já serve por HTTPS).

> **19/11/2026: publicados os passos 4.1 e 4.2** (commit `d1ef474`). Deploy com sucesso; as 3 migrações rodaram sem erro (`crm.0011`, `crm.0012`, `web.0010`). Em produção, o Painel das sócias abriu em menos de 1 segundo com todas as seções, e a tela 1:1 abriu com 7 criadores que precisam de 1:1 todo mês e ainda não têm 1:1 completo.

> **19/11/2026: publicados o passo 4.3 e o resumo do mês no app** (commits `a061f49` e `66051c6`). 5 migrações sem erro; Dashboard (2,5 s) e painel (0,8 s) abriram em produção. **Defeito achado na conferência e corrigido em seguida (`web/month_items.py:weeks_readable`):** a lista "Diamante em risco" mostrava 4 criadores com "batalhas em queda forte (0 contra 383 por semana)". Novembro (01 a 17) foi importado de uma vez em 18/11, então a semana de 09 a 15 ficou vazia. Agora os sinais pelos números só valem quando as 4 semanas comparadas têm leitura própria. **Decisão da Mariana de 19/11 (opção A):** a mesma proteção vale para a fila. Semana sem leitura própria não gera queda, subida nem semana irregular, e a sugestão de visita não usa a queda (`data/states.py:weeks_readable`, regra registrada em `docs/regras-estado-prioridade.md`, teste em `tests/test_itens_do_mes.py`). A Mariana vai importar as leituras de novembro semana a semana (acumuladas de 01/11 até cada domingo) para o app voltar a ter as semanas de novembro.

> **22/11/2026: card novo da fila do dia** (commit `13aad32`, pedido da Mariana com o modelo `dashboard_card_layout_alternativo.html`). Cabeçalho com o @ e etiquetas em pílula (status colorido: vermelho para Inativo, Sem LIVE e Queda; verde para Subindo; amarelo para Irregular e Horas sem retorno), Copiar, Ficha e Adiar em ícones de 32px; motivo abaixo; mensagem sempre visível em largura total; rodapé com "Marcar como enviada" (o antigo "Enviei", única ação que registra o contato) e "Enviar no WhatsApp". **Com o número do criador (`CreatorPrivate.whatsapp`), o WhatsApp abre a conversa privada com a mensagem escrita (wa.me); sem número, o caminho de antes (grupo individual ou WhatsApp sem número).** Abaixo de 600px os botões do rodapé ficam empilhados. Só layout e o link do WhatsApp; a lógica dos botões é a mesma. **Decisão da Mariana de 22/11: o grupo individual vem primeiro.** Com o link do grupo cadastrado na ficha, "Enviar no WhatsApp" leva ao grupo, mesmo havendo número; só sem o link do grupo e com o número abre a conversa privada (wa.me) com a mensagem escrita; sem os dois, o caminho de antes (`web/services.py:fill_queue_messages`, teste em `tests/test_fila.py`). Conferência: 298 testes passando e 2 pulados (Playwright não instalado; e o teste do 1:1, porque 22/11 é domingo e a fila não traz tarefas).

> ⚠️ **Os logins de demonstração (`@hera.demo` e `@semana.demo`, senha `hera-demo-2026`) não podem existir em produção.** Detalhes na seção 0, "Logins de demonstração não podem existir em produção".

## 0. Plano atual (visão final de 14/11/2026)

A especificação é `docs/hera-app-visao.md`. A versão de 11/11 foi arquivada em `docs/arquivo/`. As regras que valem para tudo estão em `CLAUDE.md`. Cada etapa e cada passo só começa com aprovação da Mariana.

### Etapas da visão

| Etapa | Situação |
| --- | --- |
| 1. Mapear o app atual | ✅ 14/11 (resultado resumido abaixo) |
| 2. Base e fila do dia | Em andamento: passos 1 a 3 de 11/11 feitos; correções e decisões de 14/11 feitas; passos 2.1 a 2.7 feitos (aguardando aprovação) |
| 3. App do criador (Meu progresso como tela inicial, página educacional, pedir batalha, campanha do momento; teste com ~10 criadores) | Em andamento desde 15/11: passos 3.1 e 3.2 feitos (plano dos passos abaixo, em "Etapa 3") |
| 4. Gestão completa (batalhas com agenda, campanhas com aprovação, 1:1 com template novo, premiações, Indique e ganhe, painel das sócias) | Em andamento desde 19/11: passo 4.1 feito (plano dos passos abaixo, em "Etapa 4") |
| 5. Crescimento do criador (conquistas, marco da 1ª LIVE, calculadora "Onde posso chegar", cursos extras, IA nos rascunhos) | Em andamento desde 23/11: passo 5.1 feito (plano dos passos abaixo, em "Etapa 5") |
| 6. Login para as gestoras de Lunow e Impulse | ✅ 02/12, aprovada e publicada em 02/12 (commit `de6d49f`, Active no Railway; detalhes em "Etapa 6") |

### Correções feitas em 14/11 (erros encontrados no mapeamento)

| Correção | O que mudou | Como testar |
| --- | --- | --- |
| Quem sai perde o acesso ao app | Antes, o criador com status "saiu" continuava entrando até a anonimização (180 dias). Agora o app mostra "Seu acesso foi encerrado" assim que a saída é registrada (pela ficha ou detectada na importação). Quem está em aviso prévio continua entrando. | Registre a saída de um criador com até 15 dias de casa e entre com o usuário dele |
| Graduação pela regra certa | Antes, a fila somava diamantes de 90 dias (68 a 80 mil). Agora conta os diamantes do mês corrente, só para quem está nos 3 primeiros meses de casa. Os valores (80 mil e 90 dias) ficaram em Configurações da agência. | Fila de ação: aparece "Perto de graduar" para quem está na janela com 85% ou mais de 80 mil no mês |
| Contato só conta com "Enviei" | Antes, clicar no botão do WhatsApp já registrava um contato (o problema de "medir cliques" do diagnóstico de outubro). Agora os botões são "Copiar mensagem", "Abrir grupo" (o grupo individual da ficha; sem link, abre o WhatsApp) e "Enviei". Só o "Enviei" grava o contato e avança a cadência. Depois do "Enviei", o item sai da fila do dia. | Fila de ação e aba Mensagens da ficha |

### Decisões da Mariana em 14/11 (depois do mapeamento) e o que mudou

| Decisão | O que mudou no app | Como testar |
| --- | --- | --- |
| **Remover** a meta individual, a missão da semana e o disparo assistido | Saíram: o quadro "Meta individual" da ficha (o número do criador volta a ser só a referência do TikTok ou, sem ela, o próximo Tier); a tela e o cartão "Missão da semana" do app; o menu "Disparos" da gestão. No lugar da missão, quem está nos primeiros 14 dias vê no Início o cartão "Seus primeiros 14 dias" (regra do TikTok), que abre a tela do Tier. A central de dúvidas não diz mais que a gestão combina um número com o criador. | Entre como `streamer01@hera.demo` e como `gestora1@hera.demo`: os três itens não aparecem mais |
| **Login novo:** código de acesso + e-mail e senha | Na ficha, quadro "Acesso ao app": botão **Gerar código de acesso**. Aparece o código (ex.: `ABCD-2345`), a validade e a mensagem pronta, com "Copiar mensagem", "Abrir grupo" e "Enviei". O criador abre o app, toca em **Primeiro acesso ou senha nova**, informa o @, o código e o e-mail e cria a senha. Depois entra com e-mail e senha. Esqueceu a senha: a gestora gera outro código. Saíram o convite por e-mail, o código por e-mail e o login com Google. | Ficha de um criador sem acesso → Gerar código → abrir `/primeiro-acesso/` em uma janela anônima |
| **Painel das sócias pode mostrar bônus, receita e moedas** | Só documentação por enquanto: a regra do `CLAUDE.md` agora diz que esses valores existem só no painel das sócias (papel Admin: Mariana e Aline). O painel é da etapa 4; até lá as colunas de bônus da planilha Task continuam ignoradas. | — |

**Regras do código de acesso:** vale uma vez; vence em 7 dias (Configurações → Configurações da agência → "validade do código de acesso"); gerar outro cancela o anterior; 5 erros seguidos cancelam o código; quem saiu da agência não recebe código nem entra. Só as sócias e a gestora da carteira veem o código (regra também no banco).

**Decisões pequenas desta rodada:**

| Decisão | Motivo |
| --- | --- |
| O e-mail do criador não é conferido e nunca recupera o acesso (sem código por e-mail, sem "esqueci a senha" por e-mail, sem Google) | Quem informa o e-mail é o próprio criador. Se ele digitar errado, o dono daquele e-mail não pode conseguir entrar no lugar dele. A recuperação é sempre o código enviado pela gestora no grupo |
| A equipe (sócias, gestoras) também entra só com e-mail e senha | Uma tela de entrada só. A senha da equipe é cadastrada pelas sócias em Configurações → Usuários; a da sócia, pelo comando `criar_admin --senha` |
| O app não envia mais nenhum e-mail | O serviço de e-mail (Resend) deixa de ser necessário para publicar (passo 6 do guia) |
| O código fica guardado em texto no banco, em tabela própria com regra de leitura restrita | A mensagem pronta precisa mostrar o código para a gestora copiar; ele vale uma vez e vence |
| Senha com 8 caracteres ou mais, e não pode ser das mais comuns | Antes não havia regra de senha, porque o acesso do criador era por código no e-mail |
| O cartão "Seus primeiros 14 dias" entrou no Início no lugar da missão | Sem a missão, o novato perderia a única contagem da regra do TikTok na tela inicial. Na etapa 3 ele vira o topo do "Meu progresso" |
| A coluna "disparo assistido" dos contatos e a tabela de metas individuais foram apagadas do banco | Não havia nenhum registro nelas |
| Quem entrou pelo código não vê a pergunta "É você? @..." | Já informou o próprio @ junto com o código |

### Etapa 2: passos que faltam

Os passos de 11/11 (4 a 8) foram refeitos com as decisões de 12/11 e 14/11. A etapa 2 traz as regras atuais sem mudar o método.

| Passo | O que entra | Situação |
| --- | --- | --- |
| 2.1 Porta de importação | Endereço para o Claude enviar o arquivo da leitura diária (com chave própria); aviso quando a leitura do dia não chegou; a planilha pela tela continua como plano B | ✅ 14/11, aguardando aprovação (detalhes abaixo) |
| 2.2 Ficha do criador | Fase, trilha (sugerida pelo cadastro, confirmada pela gestão), nicho, dia e mês de aniversário (pedido no primeiro acesso, junto com a pergunta de experiência com LIVE), motivo de quem parou (lista fixa), lembretes com data, "o criador me escreveu", linha do tempo única; "Respondeu" e cada marcação viram linhas novas (nada sobrescrito) | ✅ 14/11, aguardando aprovação (detalhes abaixo; a fase entra no 2.3) |
| 2.3 Motor de fases | Chegada, Novato, Primeiro mês, Graduação, Veterano, Pausa e saída; estado da semana (Queda, Subindo, Sem LIVE, Horas sem retorno, Irregular, Novo, Estável) e os 3 sinais, como na automação semanal; grupos novos (Bronze T1, Prata T2–T3, Ouro T4, Diamante T5+); radar de graduação diário | ✅ 14/11, aguardando aprovação (detalhes abaixo, com o complemento do estado da semana) |
| 2.4 Fila do dia | Ordem em 4 blocos (suporte e restrições → o que tem data → o que vem do dado → rodízio); uma mensagem por dia por criador; relógio de 4 dias sem contato (segunda a sábado); teto de 30 por gestora; domingo sem envios; régua sem LIVE 4, 14, 21 e 30 dias; "Adiar com motivo" no lugar de "dispensar por 7 dias" | ✅ 14/11, aguardando aprovação (detalhes abaixo) |
| 2.5 Quadro de onboarding | Alertas do D3 e do D7; relógio "entrou e não abriu LIVE" (D2, data combinada, D3, D5, D7, D10, D14); travas (passo só depois de "Respondeu" ou do dado); cadência de não-resposta entra sozinha na fila | ✅ 14/11, aguardando aprovação (detalhes abaixo) |
| 2.6 Biblioteca de mensagens | Textos do Playbook palavra por palavra, por trilha e nicho; histórico de versões; verificador de tom aplicado às mensagens; saem os modelos de resumo de números (REL-MES e LEMBRETE-SEMANA) | ✅ 14/11, aguardando aprovação (detalhes abaixo) |
| 2.7 Carteiras | Tela de divisão dos criadores entre gestoras; "Hoje não trabalho" com cobertura por uma sócia ou recrutadora | ✅ 15/11, aguardando aprovação (detalhes abaixo) |

### Passo 2.1, o que mudou (porta de importação)

- **Endereço novo, sem login:** `POST /api/importacao/backstage/`, com a chave no cabeçalho (`Authorization: Bearer hera_...`) e a planilha "Dados do criador" no campo `file`. Responde em JSON: `"ok": true` quando os dados entraram (ou o arquivo era repetido); `"ok": false` com o motivo em `"mensagem"` quando não gravou.
- **Mesmo importador da tela.** A porta usa `data/importer.py`: mesma validação, mesmo "desfazer", mesmo recálculo. O lote fica marcado como "leitura automática" no histórico.
- **Chave por agência, gerada só pelas sócias** em Importar dados → Leitura automática. O texto aparece uma vez; o banco guarda só o resumo. Gerar outra cancela a anterior; "Desligar" cancela sem gerar outra.
- **A porta só grava sozinha leitura limpa.** Com linha com erro, mais de 5 saídas de uma vez, nenhuma linha válida ou período no futuro, o lote fica em pré-visualização, as sócias e as gestoras são avisadas no sininho e o Dashboard mostra "Conferir e gravar". Arquivo ilegível, formato desconhecido ou planilha Task: recusado, com aviso.
- **Aviso de que a leitura não chegou:** com a leitura automática ligada, o Dashboard diz "ainda não chegou (esperada até as 10h)" e, depois das 10h, "não chegou até as 10h. Plano B: suba a planilha".
- **Defeito antigo corrigido no importador:** arquivo só com criadores novos ficava sem período na pré-visualização ("período None a None").

**Como testar o passo 2.1:** entre como `admin@hera.demo` → Importar dados → **Ligar: gerar chave** → copie as instruções. No PowerShell, rode o comando `curl.exe` das instruções apontando para um arquivo da pasta `seeds/`. Um arquivo já importado responde "repetido"; um arquivo novo aparece no Histórico como "leitura automática".

**Decisões pequenas do passo 2.1:**

| Decisão | Motivo |
| --- | --- |
| A chave fica no banco (só o resumo), gerada pela tela, e não em variável do servidor | As sócias trocam a chave sozinhas, sem mexer no Railway; e cada agência tem a sua |
| Leitura com problema fica esperando conferência, em vez de gravar o que der | Na tela, alguém olha a pré-visualização antes de gravar; na porta, ninguém olha. Saída detectada bloqueia o acesso do criador, então várias saídas de uma vez pedem um olho humano |
| Limite de 5 saídas e hora-limite das 10h, os dois em Configurações da agência | Valores de partida, para calibrar com o uso |
| A planilha Task não entra pela porta | O fechamento continua com as sócias e o financeiro |
| O aviso de "não chegou" aparece no Dashboard, sem notificação no sininho | A rotina que cria notificações roda às 6h, antes da leitura; o Dashboard é a tela inicial da gestora. O aviso de 2 dias sem importar continua valendo |
| Avisos de leitura recusada ou em conferência não se repetem no mesmo dia enquanto não forem lidos | Se o envio for repetido várias vezes com o mesmo problema, o sininho não enche |

**O que falta fora do app para a leitura automática funcionar:** a rotina do Claude que abre o Backstage todo dia, exporta "Dados do criador" e envia para a porta (é a rotina que hoje alimenta o Acompanhamento Semanal). E o app publicado: enquanto ele roda só neste computador, a porta só existe com o app ligado aqui.

### Passo 2.2, o que mudou (ficha do criador)

- **Quadro "Cadastro":** trilha (o cadastro do criador sugere, a gestão define), nicho, recrutadora (lista de quem tem o papel Recrutadora: hoje Fernanda e Adrielly), "indicado por" (@ de um criador da Hera, mesmo de outra carteira) e aniversário (dia e mês). Cada troca vira uma nota na linha do tempo. A ficha de quem indicou mostra "Indicou: @...".
- **Primeiro acesso do criador:** depois do termo, uma tela pergunta se já fez LIVE (sugere a trilha) e o dia e mês do aniversário (opcional, sem ano).
- **Linha do tempo única** no lugar de "Notas" e "Contatos recentes": envios, respostas, notas, 1:1, motivos, lembretes, batalhas, saídas e códigos de acesso, com data e autor.
- **"Respondeu" e "O criador me escreveu"** viram linhas novas, com um resumo opcional. Nada é escrito por cima.
- **Lembretes com data:** entram na fila de ação no dia marcado e saem com "Feito".
- **"Parou de fazer LIVE?":** motivo em lista fixa (viagem, saúde, trabalho ou estudo, problema técnico, desmotivou com o porquê, problema pessoal, outra agência, não respondeu, outro), data de volta e observação.
- **Saída:** o motivo da lista passou a ser obrigatório.
- **Aba "Batalhas" (pedido da Mariana em 14/11):** a gestora registra data, oponente, rounds, resultado, diamantes dos dois lados e uma observação para as próximas. Mostra o placar do histórico e os pedidos feitos pelo app. O criador não vê.
- **Defeito antigo corrigido:** os botões da ficha que voltavam para uma aba ("Respondeu", cadência, onboarding) caíam em página de erro; agora voltam para a aba certa.

**Como testar:** entre como `gestora1@hera.demo` → Creators → abra um criador. Para a recrutadora aparecer na lista, a pessoa precisa ter o papel Recrutadora em Configurações → Papéis.

**Decisões pequenas do passo 2.2:**

| Decisão | Motivo |
| --- | --- |
| A fase do criador ainda não aparece na ficha | Ela é calculada pelo motor de fases (passo 2.3) e entra junto com ele |
| Nicho é texto livre por enquanto | A lista de nichos está no Playbook novo e entra no passo 2.6 |
| "Indicado por" aceita criador de outra carteira e mostra só o @ | A indicação cruza carteiras; o @ é público, os dados do outro criador continuam fechados |
| A data de volta fica registrada, mas ainda não silencia alertas | O silêncio até a volta e a mensagem de boas-vindas entram com a régua de 4, 14, 21 e 30 dias (passo 2.4) |
| Marcações do onboarding continuam podendo ser desmarcadas | Cada clique fica no registro de ações (Configurações → Audit logs); o quadro novo é o passo 2.5 |
| O bônus do Indique e ganhe não é calculado | Depende do regulamento (etapa 4); o campo "indicado por" já guarda o dado |

### Passo 2.3, o que mudou (fases, grupos e radar de graduação)

- **Motor de fases** (`data/phases.py`): Chegada, Novato, Primeiro mês, Graduação, Veterano, Pausa e Saída. A fase é calculada na hora, pela data de entrada e pelos dados do Backstage; ninguém marca. Aparece no topo da ficha e na lista de Creators (coluna, filtro e CSV).
  - Chegada: até o D14, enquanto não há nenhum "Enviei" registrado nem LIVE.
  - Novato: até fechar 5 dias válidos e 15h, ou até o D14.
  - Primeiro mês: até o D30. Graduação: até o fim da janela (90 dias). Veterano: depois.
  - Pausa: 4 dias sem LIVE para quem já fez LIVE, quem nunca abriu LIVE depois do D14, ou aviso prévio. A ficha mostra a fase anterior ("antes: Veterano").
- **Grupos da visão:** Bronze T1, Prata T2–T3, Ouro T4, Diamante T5 ou mais. A tela "Meu Tier" do criador e a central de dúvidas leem as faixas de Configurações. O grupo de cada criador é refeito na próxima importação.
- **Radar de graduação** (menu 🚀 Graduação): quem está na janela, diamantes do mês, quanto falta, ritmo por dia, quanto precisa por dia, projeção, aviso de último mês da janela, graduações anteriores, última mensagem e total no mês, próximo 1:1. Atualiza a cada importação. A ficha mostra o mesmo resumo.
- **Não feito: estado da semana, sinais e prioridade.** A visão manda trazer as regras da automação semanal "como estão", e elas não estão neste computador. Entram quando a Mariana trouxer as regras.

**Como testar:** entre como `gestora1@hera.demo` → Creators (coluna e filtro Fase) → abra um criador → menu Graduação.

**Decisões pequenas do passo 2.3:**

| Decisão | Motivo |
| --- | --- |
| A fase não é gravada no banco, é calculada a cada tela | Nunca fica desatualizada e não precisa de rotina |
| "Primeiro contato" da Chegada = primeiro "Enviei" registrado | É o único sinal de contato que o sistema tem |
| A Pausa vale também durante o Novato | A visão diz "de qualquer fase depois da chegada"; os alertas do D10 ao D14 continuam na fila |
| Limite da Pausa (4 dias) em Configurações da agência | Regra de contato da visão; pode mudar |
| A janela de graduação conta 90 dias corridos da entrada | Já era assim na fila; "3 primeiros meses" da visão |
| O alerta "sem LIVE" da fila continua em 7 dias | A régua de 4, 14, 21 e 30 dias é o passo 2.4 |

### Passo 2.3, complemento (estado da semana, segmento, prioridade e sinais)

As regras chegaram em `docs/regras-estado-prioridade.md` (extraídas do script do Acompanhamento Semanal) e entraram como estão, em `data/states.py`:

- **Estado da semana**, na ordem do script: Inativo 30d+, Sem LIVE, Queda, Subindo, Novo, Horas sem retorno, Irregular, Estável.
- **Segmento** (Top, Médio, Desenvolvimento, Base), pelo maior entre o mês anterior e a projeção do mês. **Não é o grupo** (Bronze, Prata, Ouro, Diamante): o segmento prioriza a fila, o grupo serve às campanhas internas.
- **Prioridade 1, 2 e 3** e os **sinais** (quase sem batalhas, fã-clube parado, N dias válidos).
- **Faixas de graduação** do script no radar: Conferir graduação, Bateu a marca, No ritmo, Precisa acelerar, Difícil no mês, No radar, Em formação. **Potencial de graduação** (1:1 mensal) = No ritmo e Precisa acelerar.
- Aparecem na ficha (linha "Semana / Segmento / Prioridade / sinais") e em cada item da fila.

| Diferença para o script | Motivo |
| --- | --- |
| O sinal "Sem vídeos" não é calculado | A exportação "Dados do criador" não traz a coluna de vídeos novos |
| "Dias sem LIVE" sai do último dia com LIVE nos dados importados | O app não recebe a data da última LIVE |
| As semanas saem da diferença entre importações | Com importação diária, fica igual ao script; com buracos de vários dias, os dias do buraco caem na semana em que a importação voltou |

### Passo 2.4, o que mudou (fila do dia)

- **Ordem em 4 blocos:** 1. suporte e pedidos; 2. o que tem data; 3. o que vem do dado; 4. rodízio.
- **Uma mensagem por dia por criador.** Vale a primeira pela ordem da fila; as outras esperam o próximo dia livre. Quem já recebeu um "Enviei" hoje não aparece de novo.
- **Rodízio:** quem fica 4 dias (segunda a sábado) sem mensagem individual entra na fila. A mensagem é escolhida pelo que há de novo (app, próxima aula, campanha aberta, pergunta aberta), sem repetir o modelo da última vez. Novatos (até o D14) e quem está na régua sem LIVE ficam fora do rodízio.
- **Teto de 30 mensagens por gestora por dia.** O que passa fica para amanhã, começando pelo rodízio; o painel mostra quantas ficaram.
- **Domingo sem envios:** ficam só dúvidas e pedidos.
- **Régua sem LIVE em 4, 14, 21 e 30 dias** (no lugar do alerta de 7 dias). No 4º dia, pergunta aberta; no 30º, pedido de decisão às sócias. Se o criador informou data de volta, silêncio até lá; chegou a data sem LIVE, mensagem de boas-vindas de volta.
- **Do dado:** Queda (desde segunda, com o diagnóstico "caíram as horas ou os dias" antes de qualquer outra coisa), Subindo e Irregular (a partir de quarta).
- **Com data:** regra dos 14 dias em risco, cadência de não-resposta, aniversário (no dia e 30 dias antes), batalha oficial em até 4 dias (checklist), lembretes, 1:1 atrasado.
- **"Adiar com motivo"** no lugar de "dispensar por 7 dias": motivo obrigatório, volta na data escolhida e fica na linha do tempo.
- **13 modelos de mensagem novos**, com textos provisórios até o Playbook entrar: régua (4), boas-vindas de volta, queda com horas mantidas, reconhecimento, aniversário (2) e rodízio (4). **No passo 2.6 entraram os textos do Playbook; continuam provisórios só o de 14 dias sem LIVE, o de queda e o de reconhecimento.**

**Como testar:** entre como `gestora1@hera.demo` → Dashboard. Com os dados de demonstração (até setembro) quase todos aparecem como inativos; a fila fica realista depois de uma importação atual.

**Decisões pequenas dos passos 2.3 (complemento) e 2.4:**

| Decisão | Motivo |
| --- | --- |
| "Caíram as horas ou os dias" = semana 30% abaixo da mediana das 3 anteriores | Mesmo corte de 30% da queda de diamantes; o script não define esse número |
| O convite de aniversário fica na fila de 30 a 24 dias antes | Se a gestora não enviar no dia exato, o item não se perde |
| Limites (4 dias, teto de 30, régua 4/14/21/30) em Configurações da agência | A visão manda calibrar o teto com a Anna depois de duas semanas |
| O teto conta por gestora da carteira | Cada gestora tem o seu limite |
| Itens de mensagem sem "Enviei" continuam na fila nos dias seguintes | Regra da visão: só sai com "Enviei", adiamento ou mudança no dado |

**Não entrou no 2.4 (itens da "Rotina diária e agenda do mês" que dependem de outras partes):** restrição ou banimento (depende do aviso no app, etapa 3), sugestão de visita, acompanhamento de campanha e véspera do fechamento (dependem da leitura de campanhas), rodada de batalhas do dia 8, resumo do mês, lista "Quase lá", nível novo e módulo de curso concluído. O relógio de "entrou e não abriu LIVE" é o passo 2.5. A cobertura de ausência ("Hoje não trabalho") é o passo 2.7.

### Ajustes de 14/11 à noite (regras v2, tabela de tipos, restrição, visita) e passo 2.5

**Regras v2.** `docs/regras-estado-prioridade.md` foi substituído pela versão com os cortes do diagnóstico de queda. No código: horas caíram = abaixo de 0,7 × a **média** das 3 semanas anteriores; dias caíram = 2 dias válidos a menos que a média; basta um dos dois. Diamantes continuam com **mediana**, de propósito.

**Conferência com a semana real.** O comando `python manage.py demo_semana --arquivo "..\exemplo-semana.json"` carrega a semana de 02 a 08/11 (81 criadores, números reais, nomes trocados) numa agência de demonstração separada (`semana-demo`, logins `admin@semana.demo` e `gestora.a@semana.demo` até `gestora.e@semana.demo`, senha `hera-demo-2026`). O arquivo fica **fora** do repositório, em `HERA\creator-hub\`. Resultado: estado, segmento e prioridade do app iguais aos do script em **80 de 81** criadores. A diferença é um criador que abriu uma LIVE sem horas registradas: o script sabe pela data da última LIVE, que o app não recebe.

**Fila com a semana real (segunda 09/11, sem nenhum contato registrado antes):** 72 mensagens (29 da régua sem LIVE, 31 do rodízio, 5 quedas, 7 de onboarding) e 13 sugestões de visita. Com as carteiras do arquivo, a maior gestora fica com 26, abaixo do teto de 30. Se uma gestora só cuidasse dos 81, 42 passariam do teto no primeiro dia e o acumulado levaria 3 dias para zerar. Depois do primeiro ciclo, o rodízio espalha os contatos (81 criadores ÷ 4 dias ≈ 20 por dia).

**Tabela de tipos da fila.** `web/services.py:ITEM_TYPES` declara todos os tipos de item, com o bloco de cada um, inclusive os que ainda não geram nada (campanha, rodada do dia 8, resumo do mês, Quase lá, nível novo, módulo concluído). `COLLECTORS` diz quem gera cada tipo. Tipo novo = uma linha em cada tabela; ordenação, teto, domingo e "uma por dia" não mudam.

**Restrição ou banimento.** Quadro na ficha para abrir e encerrar o caso. Com o caso aberto, o criador fica no bloco 1 da fila todo dia (também no domingo), com os passos e o número do dia. No 4º dia sem solução (configurável), a rotina diária avisa as sócias e a ficha mostra "com as sócias".

**Sugestão de visita.** Até 3 por gestora por dia, nesta ordem: queda de prioridade 1, novato nos 5 primeiros dias de LIVE, grupo Diamante, potencial de graduação, 14 dias ou mais sem visita. Sempre com o motivo. "Visitei" na ficha, com nota de 1 a 3. É tarefa, não gasta a mensagem do dia. Quem está sem LIVE não é sugerido; quem recebeu visita nos últimos 7 dias também não.

**Passo 2.5 (quadro de onboarding).** Entrou como o tipo "onboarding" da fila:
- **Entrou e ainda não abriu LIVE:** D1 boas-vindas e convite para o app; D2 regra dos 14 dias (sempre) e combinar a data, que fica na ficha; data combinada que passou sem LIVE (apoio e, no dia seguinte, "tá tudo bem?"); D3 apoio; D5 entender o motivo, com aviso a quem recrutou; D7 mensagem transparente; D10 último dia possível, com aviso às sócias; D11 a D14 pedido de encerramento às sócias.
- **Quem já abriu LIVE:** conferências do D3 e do D7, regra em risco do D10 ao D14, reconhecimento ao fechar a regra, conversa de evolução no D15.
- **Trava da não-resposta:** mensagem sem "Respondeu" e sem LIVE depois dela puxa a cadência (+24h, +2d, +3d, +5d) sozinha. "Respondeu" ou uma LIVE encerram.
- **Quadro de Onboarding:** nova coluna "Próximo passo" e a situação da 1ª LIVE (feita, combinada ou sem LIVE).
- 4 modelos novos para quem não abriu LIVE (D3, D5, D7, D10), com texto provisório. **Trocados pelos textos do Playbook no passo 2.6.**

**Decisões pequenas:**

| Decisão | Motivo |
| --- | --- |
| A semana real fica fora do repositório e numa agência separada | Regra do projeto: nenhum dado real no código; e nada se mistura com os dados principais |
| Os nomes das gestoras do arquivo viram "Gestora A" a "Gestora E" | São nomes reais |
| Visita: quem foi visitado há menos de 7 dias não é sugerido de novo | A visão não define; evita sugerir a mesma pessoa todo dia |
| O roteiro do D1 ao D15 mostra um passo por dia, o mais adiantado ainda não enviado | Regra de uma mensagem por dia; o roteiro completo por trilha e nicho vem do Playbook (2.6) |
| ~~A cadência automática vale só no onboarding (até o D15)~~ **Mudou no 2.6:** vale para a carteira inteira | Decisão da Mariana: depois do D15 a cadência é acionada pela régua de sem LIVE (ver o passo 2.6) |
| O aviso do D10 "no caminho" não existe como item separado | Pelo motor, no D10 quem não fechou a regra já está em risco |

### Passo 2.6, o que mudou (biblioteca de mensagens)

O Playbook do Gestor (revisão de novembro de 2026) está em `docs/playbook-gestor-hera.md`. É a fonte dos textos.

- **Biblioteca com 88 mensagens** (79 scripts e 9 variações), palavra por palavra: 65 do Playbook, 19 do roteiro online (as variações por trilha e por "faz batalha", a estratégia de quem já tem nível e público e as mensagens de batalha oficial) e 4 **provisórias**, que o Playbook não traz.
- **Tela nova: Gestão → 💬 Mensagens.** Mostra tudo por etapa, com busca, filtro por trilha, as variações, as variáveis de cada texto e o guia de ajustes por nicho (5 nichos). Toda a equipe lê. **Só as sócias e quem tem o papel Conteúdo editam.**
- **Histórico de versões.** Cada mudança guarda o texto anterior, com data e quem trocou. Dá para restaurar uma versão antiga. Nada é sobrescrito.
- **Verificador de tom nas mensagens.** Não deixa salvar texto com "meta", "cobrança", "prazo", "horário" (menos "horário de Brasília") ou escrito só no feminino ("bem-vinda", "pronta").
- **Variação certa para cada criador.** A ficha ganhou "Nicho" (lista dos 5 do Playbook) e "Faz batalha?". A fila e a aba Mensagens da ficha escolhem sozinhas a versão da trilha do criador e a versão "sem batalha". A aba Mensagens virou "Roteiro deste criador": mostra a trilha, os ajustes do nicho e marca o que é de outra trilha.
- **Saíram** os modelos de resumo de números pelo WhatsApp (REL-MES e LEMBRETE-SEMANA) e a mensagem provisória do D3.
- **As 4 provisórias de "Entrou e ainda não abriu LIVE"** foram trocadas pelos textos do Playbook (D5, D7, D10 e encerramento até o D14). O D3 usa a mensagem de apoio do roteiro.
- **Roteiro do D10 ao D15 como no Playbook:** D10 "no caminho" (3 dias válidos ou mais) ou "uma ajudinha com a contagem" (0 a 2); D12 e D13 reforço, ou transparência com 0 a 2 dias válidos e sem LIVE desde o D10; D14 reconhecimento ou acolhimento; D15 conversa de evolução ou encerramento com aprovação das sócias.
- **Cadência de não-resposta na carteira inteira.** No onboarding ela entra depois de qualquer mensagem do roteiro sem resposta. Depois do D15, entra depois da pergunta aberta do 4º dia sem LIVE (e do contato dos 14 dias): +24h, +2 dias, +3 dias no privado, +5 dias. Depois do +5 dias sem resposta, a fila pede para a gestora acionar quem recrutou, e a rotina diária avisa a recrutadora. "Respondeu" ou uma LIVE encerram.
- **Visita, as duas pontas:** quem recebeu visita há menos de 7 dias não é sugerido; quem está há 14 dias ou mais sem visita registrada entra na lista. Agora com teste.
- **Semana sintética para os testes:** `tests/fixtures/semana-sintetica.json`, 10 criadores inventados, um de cada estado. Os testes não dependem mais de arquivo de fora. A semana real continua fora do repositório.

**Como testar:** entre como `admin@hera.demo` → 💬 Mensagens → abra uma mensagem, mude o texto, salve e veja o histórico. Tente salvar um texto com "horário": a tela barra. Na ficha de um criador, mude a trilha e o "Faz batalha?" e abra a aba Mensagens.

**Conferência depois da mudança (15/11):** 168 testes passando e 1 pulado (o da tela do criador em 375px, que precisa do Playwright instalado; já era pulado antes). As telas novas foram conferidas pelos testes, não abertas no navegador. Semana real recarregada: 80 de 81 criadores iguais ao script (a mesma diferença de antes). Fila da segunda 09/11: 73 mensagens e 13 sugestões de visita; todas as mensagens com texto pronto e nenhuma variável sem preencher; maior carteira com 27, abaixo do teto de 30.

**Decisões pequenas do 2.6:**

| Decisão | Motivo |
| --- | --- |
| A trilha "Primeira LIVE" usa o modelo geral; as outras trilhas têm variação só onde o roteiro muda o texto | É assim que o Playbook e o roteiro estão escritos |
| Sem trilha definida pela gestão, vale a trilha sugerida pelo cadastro | A gestora não fica sem roteiro enquanto não confirma a trilha |
| Texto editado pela Hera nunca é trocado ao preparar a agência de novo; só a carga de uma revisão do Playbook troca, e guarda a versão anterior | Edição da Hera não pode se perder |
| Os textos do Playbook que o verificador barraria entraram como estão, marcados com alerta na tela | Fidelidade ao Playbook; a decisão de mudar o texto é da Mariana (lista abaixo) |
| Fora do onboarding, o item da cadência avisa "ajuste antes de enviar" | Os textos da cadência falam com quem está chegando ("o vídeo abriu?") |
| Depois do +5 dias, "acionar quem recrutou" é tarefa na fila (do dia seguinte até 6 dias depois), não mensagem ao criador | A conversa é entre a gestora e a recrutadora |
| O app não liga em produção se achar login de demonstração no banco (trava `hera.E002`) | A senha desses logins é pública |

### Passo 2.7, o que mudou (carteiras e "Hoje não trabalho")

**Tela nova: Gestão → 🗂️ Carteiras (só as sócias).**

- **Uma linha por gestora:** tamanho da carteira, quantos estão em onboarding, mensagens na fila de hoje (e quantas passaram do teto), quem cobre, se trabalha hoje e os dias sem trabalhar no mês.
- **Mover criadores:** filtre por carteira (ou "Sem gestora"), marque os criadores, escolha o destino e clique em Mover. Dá para mover vários de uma vez, e também tirar da carteira ("Sem gestora").
- **A troca leva o histórico junto.** Mensagens, respostas, notas e 1:1 pertencem ao criador: a nova gestora passa a ver tudo e a anterior deixa de ver, na tela e no banco. A troca aparece na linha do tempo da ficha, com quem fez. As duas gestoras recebem um aviso no app.
- **Quem cobre:** as sócias escolhem, para cada gestora, uma sócia ou uma recrutadora. Sem escolha, cobrem as sócias.
- **Últimas trocas:** lista com data, quem moveu, quantos e de onde vieram.

**"Hoje não trabalho" (no Dashboard da gestora).**

- A gestora confirma e a fila dela sai da tela. **Os itens passam para o dia seguinte, na mesma ordem.** Nada é perdido: um item só sai com "Enviei", adiamento ou mudança no dado.
- **O que não pode esperar vai para quem cobre:** D10, D12, D14, encerramento, batalha oficial e restrição. Aparece no Dashboard de quem cobre, no quadro "Cobertura de hoje".
- **Quem cobre** envia a mensagem, marca "Enviei", registra a resposta e anota. Não edita cadastro, não registra saída, não adia item e não vê o código de acesso ao app. Enxerga a carteira **só naquele dia**; no dia seguinte o acesso some sozinho.
- **As sócias** são avisadas, veem o quadro de cobertura mesmo quando quem cobre é a recrutadora, e podem marcar ou desfazer a ausência de uma gestora na tela Carteiras (para hoje ou para um dia que ainda vai chegar).
- **"Voltei: vou trabalhar hoje"** desfaz o aviso e encerra a cobertura na hora. O registro fica guardado.
- **Dias sem trabalhar no mês** aparecem na tela Carteiras, por gestora. Ausência desfeita não conta.

**Como testar** (agência `hera.demo`): entre como `admin@hera.demo` → 🗂️ Carteiras → em "Quem cobre" da Ana Gestora, escolha Rita Recrutadora e salve. Entre como `gestora1@hera.demo` → Dashboard → "Hoje não trabalho" → confirmar. Entre como `recrutadora@hera.demo`: o quadro "Cobertura de hoje" aparece no Dashboard. Volte como `gestora1@hera.demo` e clique em "Voltei".

**Conferência (15/11):** 180 testes passando e 1 pulado (o mesmo de antes). As telas novas abriram no servidor local com os logins de demonstração; os cliques (mover, avisar ausência, cobrir) foram conferidos pelos testes, não à mão no navegador.

**Decisões pequenas do 2.7:**

| Decisão | Motivo |
| --- | --- |
| Quem escolhe quem cobre são as sócias, não a gestora | É essa escolha que dá acesso à carteira. A regra vale também no banco: a gestora só consegue marcar a própria ausência de hoje, com quem as sócias definiram |
| Quem cobre enxerga a carteira inteira da gestora ausente naquele dia, mas o Dashboard mostra só o que não pode esperar | Os itens urgentes mudam ao longo do dia (uma restrição nova, uma leitura nova). Travar o acesso só nos criadores urgentes faria quem cobre perder a ficha logo depois do "Enviei" |
| Quem cobre só registra contato (Enviei, Respondeu, nota) | O mínimo para cumprir o item. Cadastro, saída, adiamento e código de acesso continuam com a gestora e as sócias |
| "Encerramento" que não pode esperar é o do onboarding (até o D14 e o D15) | É onde um dia faz diferença: até o D14 o criador pode voltar sem espera. O encerramento dos 30 dias sem LIVE espera a gestora voltar |
| O reconhecimento de quem fechou a regra só é urgente a partir do D14 | Antes disso, um dia de espera não muda nada |
| Batalha oficial urgente = batalha aprovada nos próximos 4 dias (o checklist) | O pedido de batalha ainda pendente espera a gestora |
| Quem cobre é sócia ou recrutadora; outra gestora não cobre | É o que a visão diz. Se a Hera quiser, é uma linha de configuração |
| A ausência é por dia. Para ausência longa, as sócias passam os criadores para outra carteira | A visão fala em "pular um dia"; em vários dias seguidos os itens comuns se acumulariam sem ninguém cuidar |
| O "dia" da ausência é o dia de Brasília | É o dia de trabalho da gestora. A fila continua contando pelo dia do TikTok, que vira às 21h |
| A ausência marcada no domingo conta como dia sem trabalhar | A fila de domingo já não traz envios; o botão continua disponível para os pedidos e as restrições |
| Na ficha, o quadro Carteira só lista gestoras com o papel ativo | Não dá para mandar criador para quem não é mais gestora |

### Etapa 3: app do criador (plano dos passos)

Pedida pela Mariana em 15/11. A visão diz que cada etapa começa quando a anterior está em uso de verdade; a etapa 2 ainda não foi publicada, então a etapa 3 está sendo construída em paralelo e o teste com cerca de 10 criadores fica para depois da publicação.

| Passo | O que entra | Situação |
| --- | --- | --- |
| 3.1 Meu progresso | A tela inicial do app: topo que muda com a fase (contagem dos 14 dias ou Meu nível), frase do mês, "No seu ritmo", graduação, campanha do momento, pedir batalha, semanas do mês com a mais fraca destacada, aula recomendada e meses desde a entrada. "Tier" vira "Nível" no app. Saem "Acelerar" e "precisa/dia" | ✅ 15/11, aguardando aprovação (detalhes abaixo) |
| 3.2 Página educacional (Hera Academy) | Módulos 1 a 7 que abrem por nível e por marco ("abre no Nível 3", "abre depois da sua 1ª LIVE"), liberação antes da hora pela gestão, sem "obrigatória", aula recomendada pelo ponto mais fraco do mês e a escolha da gestora na ficha | ✅ 18/11, aguardando aprovação (detalhes abaixo) |
| 3.3 Batalha oficial | Pedido pelo modelo oficial, com os 7 dias de antecedência; confirmação e checklist do dia no app; histórico | ✅ 18/11, aguardando aprovação (detalhes abaixo) |
| 3.4 Campanhas | Lista só das campanhas em que o criador participa, com a regra resumida e o botão para o TikTok; campanha do momento escolhida por criador (a nota por encaixe, chance, prêmio e esforço depende da leitura de campanhas) | ✅ 18/11, aguardando aprovação (detalhes abaixo); falta ligar a leitura automática no Claude |
| 3.5 Ajuda | Dúvidas com as palavras novas (Nível), pedido de conversa, aviso de restrição ou banimento (abre o caso e vai para o topo da fila), regras de saída e os casos de inelegibilidade | ✅ 18/11, aguardando aprovação (detalhes abaixo; textos da central em revisão pela Mariana) |
| 3.6 Meu plano | Dias de LIVE que o criador escolhe, objetivos dele e lembretes desligados por padrão | ✅ 19/11, acesso pelo cartão da tela inicial e pelo Perfil (decisão da Mariana) (detalhes abaixo) |
| 3.7 Teste com 5 criadores | Lista de quem testa, roteiro do teste e a medida de quem abriu o app na semana | ✅ 19/11 no app; roteiro em revisão pela Mariana; o teste em si depende da publicação e dos vídeos (detalhes abaixo) |

Ficam para as etapas seguintes, como diz a visão: simulador "Onde posso chegar", marco da 1ª LIVE e conquistas (etapa 5); Indique e ganhe, premiação e mural de vagas de batalha (etapa 4); notificação push.

### Passo 3.1, o que mudou (Meu progresso, a tela inicial)

O app agora abre em **Meu progresso**. A tela Desempenho foi unida a ela (o endereço antigo leva para lá).

De cima para baixo:

1. **Topo, que muda com a fase.** Do D1 ao D14, sem a regra fechada: a contagem dos 14 dias (dias válidos e tempo de LIVE), com o selo "regra do TikTok", a data em que a contagem termina e o próximo passo. Daí em diante: **Meu nível**, o próximo nível com a faixa de diamantes, quanto falta e os números do mês.
2. **A frase do mês**, uma linha só, nas três versões da visão: no ritmo de subir de nível; perto, faltando pouco; abaixo do mês passado (o fato e o convite para a aula).
3. **No seu ritmo:** "Mantendo esse ritmo, você fecha o mês em torno de X 💎", sempre com "Estimativa pelo seu histórico, não é garantia".
4. **Graduação** (depois do D30, com a janela aberta): diamantes do mês contra os 80 mil, quanto falta, o ritmo por dia e quantos meses restam, com o selo "regra do TikTok".
5. **Campanha do momento:** uma só. Abre no TikTok.
6. **Pedir batalha oficial.**
7. **Semanas deste mês**, com a mais fraca destacada e o motivo ao lado ("menos dias de LIVE que na sua melhor semana"). A semana em andamento não é comparada.
8. **Aula recomendada.**
9. **Meses desde a entrada**, com os diamantes e o nível de cada mês e o melhor mês em dourado.

Também mudou:

- **"Tier" virou "Nível" em todo o app do criador.** A tela "Meu nível" mostra a faixa de diamantes de cada nível e os grupos. Na gestão continua "Tier".
- **Saíram** "Acelerar", "precisa/dia", a porcentagem "do caminho" e as barras de horas e de dias com alvo. A tela mostra fatos; a única projeção é a do ritmo, como estimativa.
- **"Dados até dd/mm"** e a hora da última atualização no alto da tela.
- **Barra de baixo:** Início, Academy, Campanhas, Batalhas e Dúvidas. Avisos, Benefícios e Pesquisa ficaram no fim da tela inicial.

**Como testar:** entre como `streamer01@hera.demo`. Para ver a contagem dos 14 dias, use um criador que entrou há menos de 14 dias.

**Conferência (15/11):** 191 testes passando e 1 pulado (o mesmo de antes). A tela foi montada, sem erro e sem palavra vetada, para os 442 criadores do banco local (430 com o nível no topo, 12 com a contagem; 69 com o quadro de graduação). Não foi aberta no navegador nem conferida em 375px: o servidor local foi desligado pelo sistema por falta de memória e o teste de largura precisa do Playwright.

**Conferência no navegador (18/11):** aberta no Chrome como `streamer01@hera.demo`, com a página limitada a 375px de largura: nada passa da borda, os cartões aparecem certos (Meu nível, Pedir batalha oficial, Aula recomendada, Meses desde a entrada, Avisos e Benefícios) e a barra de baixo cabe inteira. Não foi conferida a contagem dos 14 dias nem o quadro de graduação no navegador. Na mesma data foi corrigido o "modo aplicativo" (PWA): ele guardava o arquivo de estilos para sempre e mostrava telas sem o visual depois de uma atualização; agora busca sempre o arquivo novo e só usa a cópia guardada sem internet (`web/views_streamer.py`, `SW`, cache `hera-v2`).

**Decisões pequenas do 3.1:**

| Decisão | Motivo |
| --- | --- |
| "Perto, faltando pouco" = 85% ou mais da marca do próximo nível | Mesmo corte que a fila da gestão usa em "perto do próximo Tier" (configurável) |
| "Abaixo do mês passado" compara com o mesmo ponto do mês passado; olha as horas e depois os dias | Primeiro cai a LIVE, depois o diamante |
| Quem já passou da marca do próximo nível vê a faixa do grupo novo ("Seus diamantes deste mês já estão na faixa do grupo Ouro. A troca de grupo acontece no fechamento do mês.") ou, se o grupo não muda, a faixa do nível | Decisão da Mariana de 18/11: forma neutra, avisando a troca de grupo. É fato: os diamantes do mês só sobem até o fechamento |
| "No seu ritmo" só aparece a partir do 3º dia do mês e arredonda o número | Nos dois primeiros dias a conta não diz nada; "em torno de" não pode parecer conta exata |
| Nos 14 dias, a tela não mostra frase do mês nem projeção | A visão: o criador ainda não tem número para mostrar |
| A campanha do momento é, por enquanto, a que fecha primeiro entre as que valem para o criador | A escolha por encaixe, chance, prêmio e esforço depende da leitura de campanhas, que ainda não chega |
| A aula recomendada é, por enquanto, a próxima aula não assistida | A escolha pelo ponto mais fraco e a troca pela gestora entram no passo 3.2 |
| Avisos, Benefícios, Pesquisa e a dica do dia continuam, no fim da tela | Não estão na visão, mas já existem; tirar é decisão da Mariana |
| O simulador e o botão Indique e ganhe não entraram | São das etapas 5 e 4 da visão |

### Passo 3.2, o que mudou (Hera Academy, a página educacional)

O nome escolhido pela Mariana em 18/11 é **Hera Academy**. A página mostra os módulos na ordem e cada um abre por nível ou por marco, como na tabela da visão:

| Quando abre (`Course.opens_on`) | Módulos na demonstração |
| --- | --- |
| No primeiro acesso | 1. Começar · 2. Primeiros 14 dias · 3. Interação |
| Depois da 1ª LIVE | 4. Batalhas |
| Ao fechar os 14 dias, ou no D15 | 5. Rotina e crescimento · 6. Nível e monetização |
| Ao chegar a um nível | 7. Estratégia avançada (Nível 3) |
| Só com liberação da gestão | Cursos extras |

- **Quem chega ao Nível 3 abre tudo**, inclusive quem vem de outra agência (o nível pode ser configurado em Configurações da agência, "Hera Academy: nível que abre todos os módulos"). Cursos extras continuam só com liberação.
- **O que não abriu diz quando abre:** "Abre depois da sua 1ª LIVE.", "Abre quando os seus primeiros 14 dias terminarem.", "Abre no Nível 3." Uma aula fechada aberta por um link (de uma dúvida, por exemplo) volta para a Hera Academy com o motivo.
- **Saiu "obrigatória"** do app, da ficha e do cadastro das aulas. A tela de boas-vindas diz "Sua primeira aula".
- **Na ficha (aba Visão), quadro "Hera Academy":** a aula que aparece no app (com o motivo da sugestão), a escolha da gestora, os módulos com a situação de cada um e o botão **Liberar agora** (e **Desfazer**), e as aulas assistidas. Liberar ou escolher aula vira nota na linha do tempo e manda um aviso para o criador no app.
- **Aula recomendada**, nesta ordem: a escolha da gestora; o ponto mais fraco do mês comparado com o mesmo ponto do mês passado (rotina, batalhas ou, com a rotina mantida, interação); a próxima aula aberta que ainda não foi vista. Cada aula diz qual ponto ajuda (campo "ponto que a aula ajuda", no cadastro da aula).
- O botão "Entenda a batalha oficial" da tela Pedir batalha só aparece quando a aula já abriu para o criador.
- Central de dúvidas: a categoria "Academy" virou "Hera Academy" e entrou a pergunta "Por que um módulo ainda não abriu?".

**Onde cadastrar:** menu **Hera Academy** da gestão (cada módulo tem "quando abre" e, se for por nível, "nível que abre"; cada aula tem "ponto que a aula ajuda").

**Como testar:** entre como `streamer01@hera.demo` e abra Academy na barra de baixo (o módulo 7 aparece com "Abre no Nível 3."). Depois entre como `gestora2@hera.demo`, abra a ficha de @bia.show001.demo, quadro "Hera Academy", e use **Liberar agora** ou escolha uma aula.

**Conferência (18/11):** 210 testes passando e 1 pulado (o mesmo de antes), 18 deles novos (`tests/test_academy.py`, com isolamento no banco). A Hera Academy e a tela inicial abriram sem erro e sem palavra vetada para os 13 criadores de demonstração com acesso. Aberta no Chrome com 375px de largura: nada passa da borda. A ficha foi aberta como gestora. O botão Liberar foi testado pelos testes automáticos, não clicado no navegador.

**Decisões pequenas do 3.2:**

| Decisão | Motivo |
| --- | --- |
| Na barra de baixo o nome fica "Academy"; o título da página é "Hera Academy" | "Hera Academy" quebra em duas linhas em 375px e desalinha a barra |
| O nível que abre módulo é o maior entre o mês fechado e o mês corrente | A visão diz "Nível 3 (80 mil no mês)": quem bate 80 mil no mês abre na hora, sem esperar o fechamento. Não muda o Tier oficial, que continua sendo o do mês fechado |
| A 1ª LIVE conta pelo dado (algum tempo de LIVE ou dia válido no Backstage) | Mesma fonte única do resto do app |
| Curso extra sem liberação não aparece para o criador | É por nicho; mostrar "só com liberação" para todos pareceria porta fechada |
| A gestora só escolhe aula de módulo que já abriu para o criador | Para indicar aula de módulo fechado, libera o módulo antes. Assim o app nunca mostra uma aula que o criador não consegue abrir |
| Quem cobre a carteira ("Hoje não trabalho") não libera módulo nem escolhe aula | Quem cobre só registra contato (regra do passo 2.7) |
| Fã-clube ainda não entra no "ponto mais fraco" | O mês fechado não guarda fãs novos. Aulas de fã-clube aparecem pela escolha da gestora ou como próxima aula |
| Os módulos antigos de demonstração ("Comece por aqui" e "Crescer com constância") viraram os 7 módulos da visão | As aulas mudaram de módulo sem perder o que já foi assistido |

**Falta (depende da Hera):** os vídeos de verdade. Os links da demonstração são `example.com`. A ordem dos vídeos e quem grava estão nos itens "Em aberto" da visão.

### Passo 3.3, o que mudou (Batalha oficial)

**No app do criador:**

- **Pedir batalha oficial** segue o modelo oficial do roteiro (BAT-PEDIDO): 1ª e 2ª opção de data, a hora em que começa, rounds (1, 3 ou tanto faz), quantos diamantes quer fazer (em branco, a Hera sugere pelo histórico), se pode ser com criador de outra agência, se quer ajuda com o banner e observações.
- **7 dias de antecedência:** as datas começam em hoje + 7. O número fica em Configurações da agência ("batalha oficial: antecedência mínima do pedido").
- **Minhas batalhas:** a próxima batalha confirmada (quando, hora, rounds, "@criador 🆚 @oponente", diamantes esperados, recado da Hera e o aviso de quando a batalha passa das 21h), o **checklist da batalha** (os 6 itens da BAT-CONF, "Antes" e "No dia", marcados um a um), os pedidos em aberto, os que não deram e o **histórico** (data e oponente).
- **Tela inicial:** com batalha confirmada, aparece "Sua batalha oficial: dd/mm às hh:mm" acima do botão de pedir.
- **Saíram** o "Pico de audiência: 20h–21h" e a hora já preenchida com 20:00 (o app não sugere hora; quem escolhe é o criador).

**Na gestão (menu Batalhas):**

- **Pedidos para responder**, com tudo o que o criador informou, e o formulário **Confirmar batalha**: escolher uma das datas do criador (ou outra), 1 ou 3 rounds, o oponente e a faixa de diamantes. A opção que não foi usada fica guardada.
- **Confirmadas**, com o texto da BAT-CONF já preenchido (**Copiar confirmação**, **Abrir grupo**, **Enviei**), quantos itens do checklist o criador marcou e **Atualizar a batalha** (o criador recebe "Sua batalha oficial mudou"; o modelo BAT-ATUALIZA aparece ao lado).
- **Sugerir outro dia ou hora, ou recusar**, com recado.
- A situação "Confirmada" só vale pelo formulário de confirmação, com o oponente.
- **Fila do dia** (decisão da Mariana de 18/11): do 4º ao 1º dia antes da batalha, a fila traz a mensagem "4 dias antes da batalha" (BAT-4D) até a gestora marcar "Enviei"; no dia, a mensagem "Dia da batalha" (BAT-DIA). O @ do oponente já entra no texto. Como são mensagens, seguem as regras da fila (uma por dia por criador, teto, domingo sem envios); a do dia tem prioridade 1.

**Como testar:** entre como `streamer01@hera.demo` e abra Batalhas na barra de baixo (há uma batalha confirmada de demonstração, um pedido e uma do histórico). Marque itens do checklist. Depois, entre como `gestora2@hera.demo` e abra o menu Batalhas.

**Conferência (18/11):** todos os testes passando (os novos estão em `tests/test_batalha_oficial.py`: regra dos 7 dias, as duas datas, confirmação, texto preenchido, checklist, histórico sem resultado, fila dos 4 dias e do dia, e isolamento entre criadores e entre carteiras). Telas abertas no Chrome: a do criador em 375px sem nada passando da borda, o clique no checklist funcionando, e a da gestão.

**Decisões pequenas do 3.3:**

| Decisão | Motivo |
| --- | --- |
| Duas datas obrigatórias e uma hora só | É o modelo oficial do roteiro ("Duas opções de data", "Horário") |
| A data mais cedo vira a 1ª opção | A gestão lê os pedidos em ordem de data |
| "Tanto faz" nos rounds no pedido; na confirmação, 1 ou 3 | O modelo oficial tem "tanto faz"; a batalha precisa de um número |
| Status "Aprovada" virou "Confirmada" e "Não aprovada" virou "Não deu desta vez" | Mesma palavra da mensagem BAT-CONF; recusa sem tom de reprovação |
| O histórico do criador mostra só data e oponente | O registro de resultado e diamantes (aba Batalhas da ficha) é interno e serve para a gestão escolher o próximo oponente; mostrar vitória e derrota viraria comparação |
| O checklist é o da BAT-CONF, palavra por palavra | É o que o criador já recebe no grupo |
| Mensagem dos 4 dias e do dia na fila, como mensagem (não tarefa) | Decisão da Mariana de 18/11. Depois do "Enviei", o item sai da fila |

**Fica para a etapa 4 (gestão completa):** sugestão de oponente do mesmo nível, agenda das batalhas e mural de vagas da semana.

### Passo 3.4, o que mudou (Campanhas)

Decisão da Mariana de 18/11: **as campanhas não são cadastradas no app.** O Claude lê no Backstage, junto com a leitura diária, a tela Operações › Campanhas, e a gestão só escolhe o foco. Conferido no Backstage em 18/11 (só olhando, sem mudar nada): "Por campanha" traz situação, período, nível recomendado, tipo (tabela de classificação, desafio de batalha ou missão), participantes/elegíveis e total de diamantes; "Por criador" traz a situação de cada criador (qualifica-se, inscrito, em andamento, encerrada); o link fica em Regras › Compartilhar › Link (`https://www.tiktok.com/t/...`); as campanhas da Hera ficam em "Campanhas dirigidas pela Agência" e chegam pela mesma leitura.

**Leitura de campanhas** (`POST /api/importacao/campanhas/`, mesma chave da leitura diária; regras em `engage/campaigns.py:receive_reading`): JSON com as campanhas e a situação de cada criador. Reenviar não duplica (a campanha é achada pelo ID do Backstage ou pelo nome com a data de início). O que a gestão decide (foco, "não oferecer", mecânica e "premia até" conferidos) nunca é sobrescrito. A situação de cada criador é trocada inteira a cada leitura; a inclusão manual da gestão fica. @ que não é da agência é ignorado e contado. Campanha nova avisa a gestão no sininho. As instruções para o Claude (com o formato) aparecem em Importar dados › Leitura automática, junto com a chave.

**Na gestão:**
- **Campanhas › Lidas do Backstage:** cada campanha com aba, tipo, nível, mecânica, participantes, quantos da carteira podem se inscrever, estão inscritos ou participam, e os botões **Foco**, **Não oferecer** e **Conferir os dados** (mecânica, premia até, resumo, prêmios e link).
- **Ficha › Campanha do momento:** a sugestão do app com o motivo em uma frase ("faz 8 batalhas por semana e só 3 participantes e premia até o 10º"), e a escolha da gestora entre as campanhas em que o criador participa (inclusive fora do foco, só para ele), "nenhuma por enquanto" ou a sugestão do app. A escolha vence a sugestão, vira nota na linha do tempo e avisa o criador.

**No app do criador:** uma lista só (saíram as abas "Destaques TikTok" e "Da Hera"), com as campanhas de foco em que ele participa, a situação dele ("Você pode se inscrever", "Inscrição feita", "Valendo agora"), o resumo e o botão para o TikTok. A campanha do momento vem primeiro e aparece na tela inicial. Sem posição e sem ranking. O rodízio da fila (ROD-CAMP) usa a campanha do momento.

**Campanha do momento (sugestão):** encaixe da mecânica com o que o criador fez nas últimas 4 semanas (batalhas, dias válidos, fãs novos, co-host), que pesa o dobro, mais a chance (participantes e até que posição premia, quando a leitura traz). Vídeos ainda não chegam na leitura diária. Prêmio comparado ao mês do criador e esforço ficam para quando o prêmio vier em número.

**Como testar:** `tests/test_campanhas.py` (porta, foco, lista do criador, sugestão, escolha da gestora, permissões e isolamento no banco). No computador da Hera há uma leitura de demonstração: entre como `streamer01@hera.demo` (Campanhas e tela inicial) e como `gestora2@hera.demo` (Campanhas e a ficha de @bia.show001.demo).

**Falta para funcionar no dia a dia:** ligar a leitura de campanhas no Claude que faz a leitura diária (copiar as instruções novas em Importar dados). A leitura roda no computador da Hera, com o Backstage logado no Chrome.

**Decisões pequenas do 3.4:**

| Decisão | Motivo |
| --- | --- |
| Do TikTok, o criador vê só as campanhas de foco (ou a escolhida para ele) | A visão pede uma campanha de cada vez; o Backstage lista dezenas |
| Campanha lida sem ninguém da Hera listado não aparece para ninguém | A leitura diz quem se qualifica; o público por Tier vale só para as campanhas antigas, cadastradas à mão |
| "Encerrada" não conta como "participa" | O criador não tem mais o que fazer nela |
| Quem pode marcar foco: sócias, gestoras e Conteúdo | Pedido da Mariana: a gestora escolhe as de foco |
| O link é aceito só se começar com `https://` (na leitura, só links do TikTok) | Evita link quebrado ou de fora no card do criador |

### Passo 3.5, o que mudou (Ajuda)

**A tela Dúvidas virou Ajuda** (na barra de baixo também). De cima para baixo: a busca; **Minha conta foi restringida ou banida**; **Falar com a Hera**; as dúvidas por tema; e **Sair da agência**.

- **Falar com a Hera:** "Tenho uma dúvida" ou "Quero conversar com a Hera" (pedido de conversa, com o assunto e o melhor jeito de falar, se o criador quiser contar). Entra na fila do dia no bloco de suporte ("Pedido de conversa pelo app") e avisa a gestora.
- **Minha conta foi restringida ou banida:** o criador conta o tipo, quando aconteceu, o que apareceu e se já fez o recurso. O aviso **abre o caso da conta** (ou completa o caso aberto), que vai para o topo da fila, e avisa a gestora (sem gestora, as sócias). O caso continua interno: o criador só vê que já avisou. A gravação do caso roda no serviço `crm/account_report.py`, como sistema, nunca na view (mesmo padrão do primeiro acesso). Encerrar o caso na ficha também fecha o aviso.
- **Sair da agência:** as regras pela data de entrada do criador ("é o seu caso"): nos primeiros 15 dias, é só avisar a Hera e dá para voltar quando quiser; depois, aviso prévio no app do TikTok e 90 dias sem agência (regra do TikTok); e os casos de inelegibilidade (mais de 300 mil diamantes em 6 meses, mais de uma conta, violações), com o texto do Playbook (SAI-03 e SAI-04). Botão **Quero conversar com a Hera**, que entra na fila como "Quer conversar sobre sair da agência". Os números 15 e 90 vêm de Configurações da agência.
- **Central de dúvidas revisada** (`engage/defaults.py`, migração `engage/0023`): "Tier" virou "Nível" (tema e respostas; a faixa de cada nível fica em Meu nível, não no texto); saíram as frases que sugeriam horas, dias ou horário ("1–2h por dia, 3–4 dias por semana", "entre 20h e 21h", "termine antes das 21h"); entraram 17 dúvidas do roteiro online (decisão 5), adaptadas para o criador ler; temas novos: Dinheiro e saque, Público e fã-clube, A Hera e os grupos. Saiu "De onde vem o número de diamantes do meu mês?". A migração só troca o texto que a gestão não editou.
- **Dicas do dia:** saíram as três que sugeriam hora e dias de LIVE, trocadas por fatos.
- **Gestão:** a tela Dúvidas mostra o tipo de cada pedido (dúvida, conversa, aviso de restrição, saída).

**Para a Mariana revisar:** `HERA\creator-hub\Central de duvidas - revisao do passo 3.5 (para revisar).txt`, com cada pergunta marcada como nova, mudou ou igual, o texto de antes e 4 pontos de atenção (mínimo do mês; "leva até 30 dias" e "perde as premiações"; graduação; a pergunta que saiu). Ele substitui o arquivo antigo de 11/11.

**Como testar:** `tests/test_ajuda.py`. No computador da Hera, entre como `streamer01@hera.demo` e toque em Ajuda.

**Decisões pequenas do 3.5:**

| Decisão | Motivo |
| --- | --- |
| O aviso de conta fica no topo da Ajuda, antes dos temas | É o caso urgente; com 13 temas, lá embaixo ninguém acharia |
| O criador não manda print pelo app; a tela pede o print no grupo | Os arquivos enviados se perdem a cada versão no Railway (até existir armazenamento) |
| O aviso de conta não aparece duas vezes na fila | O caso já tem o próprio item ("Restrição na conta: dia N") |
| "Regras da plataforma" virou "Regras do TikTok" | Mesmo selo que o app usa ("regra do TikTok") |

### Passo 3.6, o que mudou (Meu plano)

Decisões da Mariana de 19/11: (1) os lembretes chegam no sininho do app até existir notificação no celular; (2) a gestão vê o plano; (3) onde fica o acesso ela decide depois de ver a tela.

**No app do criador, tela nova "Meu plano"** (`/meu-plano/`; regras em `engage/plan.py`):
- **Meus dias de LIVE:** sete botões (seg a dom). Sem hora, sem sugestão de quantos dias. Desmarcar tudo também vale.
- **Meus objetivos:** até 3 em aberto. "Chegar a um nível" (o app mostra, com os dados de ontem, onde o Nível começa e quantos diamantes o criador tem no mês; quem já está no nível vê "Você já está no Nível X") ou "Do meu jeito" (texto livre). Botões **Consegui** (vai para "Consegui 🎉", com Desfazer) e **Apagar**.
- **Lembretes, todos desligados no começo:** "Hoje é um dos meus dias de LIVE", "Minha batalha oficial é amanhã", "Campanha que fecha hoje" e "Módulo novo na Hera Academy". Chegam no sininho, pela rotina diária. O mesmo lembrete não se repete no mesmo dia.
- No fim da tela: "A Hera vê o seu plano para combinar visitas e batalhas com você."
- **Acesso, por enquanto:** cartão "Meu plano" na tela inicial (logo depois de "Pedir batalha oficial"), com os dias e o primeiro objetivo, ou "Monte seu plano, se quiser"; e um atalho no Perfil. A barra de baixo não mudou.

**Na gestão:** ficha › Visão geral, quadro "Meu plano · escolhido pelo criador": dias, objetivos em aberto e os que ele conseguiu, e a data da última mudança. Só leitura.

**Segurança:** tabelas `engage_creatorplan` e `engage_creatorgoal` com RLS (`web/migrations/0009_rls_meu_plano.py`): o criador lê e grava o dele; a gestão da carteira e as sócias leem; ninguém da gestão grava (a sócia só apaga junto quando exclui o criador). A anonimização da LGPD apaga o plano e os objetivos.

**Como testar:** `tests/test_meu_plano.py` (14 testes). No computador da Hera, entre como `streamer01@hera.demo` e toque no cartão "Meu plano" da tela inicial. Para ver a ficha, entre como `gestora2@hera.demo` e abra @bia.show001.demo.

**Conferência (19/11):** 250 testes passando e 1 pulado (o mesmo de antes). A tela e o cartão foram abertos no Chrome como streamer01 (com um plano de exemplo: seg, qua e sex, "Chegar ao Nível 2", "Fazer minha primeira batalha oficial" e dois lembretes ligados). A ficha da gestão foi conferida pelos testes, não aberta no navegador. Os lembretes foram conferidos pelos testes; a rotina diária ainda não rodou com eles no Railway.

**Decisões pequenas do 3.6:**

| Decisão | Motivo |
| --- | --- |
| Os lembretes são criados pela rotina diária, às 6h | É a rotina que já roda todo dia. No sininho a hora não incomoda ninguém; quando houver notificação no celular, o envio respeita a janela da visão (nunca entre 22h e 9h) |
| Até 3 objetivos em aberto | Foi o que a Mariana aprovou no plano; os que ele conseguiu não contam |
| Objetivo de nível mostra fato, não ritmo nem "quanto precisa por dia" | Regra da tela inicial: nada de "precisa/dia" |
| Os níveis da lista são os acima do nível atual | Escolher o próprio nível não faz sentido como objetivo |
| O aviso de módulo novo só começa depois da primeira rodada da rotina | Na primeira vez a rotina só guarda o que já estava aberto; assim ninguém recebe aviso de tudo de uma vez |
| A gestão vê dias e objetivos, mas não quais lembretes estão ligados | Lembrete é do celular do criador; não ajuda a gestão a combinar visita ou batalha |
| A tela avisa que a Hera vê o plano | Transparência sobre os dados (LGPD) |

**Acesso (decisão da Mariana de 19/11):** fica como está, pelo cartão da tela inicial e pelo atalho no Perfil. A barra de baixo não muda.

### Passo 3.7, o que mudou (teste do app com poucos criadores)

Decisões da Mariana de 19/11: **5 criadores**, escolhidos por ela depois; os **vídeos** da Hera Academy ela cadastra no sistema; o teste dura **de 2 semanas a 1 mês**; a **pesquisa do fim é identificada**.

**Gestão › 🧪 Teste do app (só as sócias)** (`/gestao/teste-do-app/`; regras em `web/app_test.py`):
- **Datas:** início e fim, com a situação (sem datas, começa em, em andamento, terminou).
- **Trava do código de acesso:** "Só quem participa do teste recebe código de acesso". Ligada, a ficha de quem não participa mostra o aviso no lugar do botão, e o serviço `crm/first_access.py:new_code` recusa (vale também para quem tentar pelo endereço direto).
- **Quem participa:** colocar pelo @ e "Tirar do teste". Cada mudança fica no registro de ações (Audit logs). A ficha mostra "no teste do app".
- **Uma linha por criador:** gestora, situação do acesso (sem código, código gerado em, entrou em), dias com o app aberto nesta semana e desde o início, última vez, áreas usadas (Meu progresso, Hera Academy, Campanhas, Batalhas, Ajuda, Meu plano) e se respondeu a pesquisa.
- **Pesquisa do fim:** botão "Criar a pesquisa": 5 perguntas, identificada, só para quem participa (campo novo `Survey.only_app_testers`), abre às 9h do último dia e fica 7 dias aberta. Aparece no fim da tela inicial do criador, como as outras pesquisas. Respostas em "Ver as respostas".

**Registro de uso do app:** cada tela do criador registra, uma vez por dia, que o app foi aberto (`app_open`, que antes só contava a tela inicial) e uma vez por dia cada área usada (`area:...`). Fica em `web/views_streamer.py:streamer_required`. O relatório que já existia ("abriram o app na semana") passa a contar qualquer tela.

**Roteiro do teste para a Mariana revisar:** `HERA\creator-hub\Roteiro do teste do app - passo 3.7 (para revisar).txt` (checklist antes de começar, convite, sugestões por semana, como a gestão acompanha, perguntas da pesquisa e como saber se deu certo, com 4 perguntas no fim).

**Como testar:** `tests/test_teste_do_app.py` (9 testes). No computador da Hera, entre como `admin@hera.demo` → Teste do app.

**Conferência (19/11):** 259 testes passando e 1 pulado (o mesmo de antes). A tela foi aberta no Chrome como admin, com um criador de exemplo e a trava ligada; depois o teste de exemplo foi desfeito no banco local (sem datas, trava desligada, ninguém no teste). Correção feita na conferência: com o teste ainda por começar, a linha "desde o início do teste" não aparece.

**Decisões pequenas do 3.7:**

| Decisão | Motivo |
| --- | --- |
| A trava vem desligada e é ligada pelas sócias na tela do teste | Ligada por padrão, a gestão não conseguiria gerar nenhum código até alguém configurar o teste |
| Não há limite de 5 na tela; ela só mostra "combinado: 5" | Se alguém sair do teste no meio, dá para colocar outro sem mexer em configuração |
| A trava não desliga sozinha no fim do teste | Abrir o app para todos é decisão das sócias, não da data |
| "Dia com o app aberto" = qualquer tela do criador aberta no dia (dia de Brasília) | É o que a visão chama de "abre o app na semana" |
| A área usada é registrada para todos os criadores, não só para quem testa | A mesma medida serve depois para o painel das sócias ("Página educacional": quem assistiu a cada módulo) |
| A pesquisa abre às 9h do último dia e fica 7 dias | Dá tempo de a gestora avisar no grupo e de o criador responder |
| A mensagem de convite ficou no roteiro, não na biblioteca de mensagens | Regra do projeto: texto novo de mensagem só entra com a aprovação da Mariana (pergunta 1 do roteiro) |

**Falta (fora do app):** publicar esta versão; cadastrar os vídeos (pelo menos os módulos 1 a 3); a Mariana escolher os 5 e revisar o roteiro.

### Etapa 4: gestão completa (plano dos passos)

Pedida pela Mariana em 19/11, com a ordem abaixo aprovada. Construída em paralelo ao teste da etapa 3 (que ainda não começou).

| Passo | O que entra | Situação |
| --- | --- | --- |
| 4.1 Painel das sócias | Números da visão, lista de aprovações (manter ou encerrar), sorteio semanal de 5 "Enviei" | ✅ 19/11, aguardando aprovação (detalhes abaixo) |
| 4.2 1:1 com o modelo novo | Canal e quem conduziu, bloco 1 automático, anotações, print, aviso de 30 dias, frequência mensal (Diamante e potencial) | ✅ 19/11, aguardando aprovação (detalhes abaixo) |
| 4.3 Itens do mês na fila | Resumo do mês, "Quase lá", nível novo, módulo concluído, sinais de risco dos Diamante | ✅ 19/11, aguardando aprovação; textos provisórios em revisão pela Mariana (detalhes abaixo) |
| 4.4 Batalhas | Agenda, sugestão de oponente por regra, mural de vagas, rodada do dia 8 | Decisão da Mariana de 19/11: **fica como está** (passo 3.3). Só mudou o pedido: o criador não escolhe mais se o oponente é da Hera ou de outra agência (campo `other_agency_ok` fica vazio; quem escolhe o oponente é a gestão) |
| 4.5 Campanhas | Posição na leitura (só gestão), 3 listas, acompanhamento na fila, aprovação das sócias das campanhas novas da plataforma | ✅ 22/11, aprovado e enviado ao GitHub (commit `16ec373`; detalhes abaixo) |
| 4.6 Premiações | Registro na ficha, aprovação das sócias, entrega (diamantes na LIVE ou Pix com recibo) e fila | ✅ 23/11, aguardando aprovação (detalhes abaixo) |
| 4.7 Indique e ganhe | Link, indicações, quanto ganhou | ✅ 22/11, partes 1 (registro, validação, cálculo e telas) e 2 (Pix, "pago" e recibo), aguardando aprovação (detalhes abaixo) |
| Ajustes de 23/11 | Mensagem editada antes de enviar; campanha nova avaliada pela gestora no Dashboard | ✅ 23/11, aguardando aprovação (detalhes abaixo) |

### Ajustes de 26/11: leitura de campanhas (pedido da Mariana)

- **Resposta do envio com as listas** (`engage/campaigns.py:receive_reading`): além dos números, `ids_novas`, `ids_para_aprovar`, `ids_sem_link` e `ids_sem_resumo` (e o número `sem_resumo`). "Sem resumo" = campanha aberta, das que vieram no envio, sem resumo, prêmios, mecânica ou "premia até". O ID é o do Backstage; sem ID, o nome com a data de início (o mesmo que a leitura pode mandar de volta como "id").
- **Consulta nova `GET /api/importacao/campanhas/pendentes/`** (mesma chave; `engage/campaigns.py:pending`, `web/views_api.py:campaigns_pending`): `sem_resumo` (em ordem: esperando avaliação, com criador da Hera inscrito ou em andamento, que terminam antes; cada uma diz o que `falta`), `sem_link` e `novas_para_aprovar`. Só campanhas ainda abertas.
- **Envio parcial não apaga nada:** campanha já gravada pode vir só com o "id" e o que mudou; campo ausente ou vazio mantém o valor gravado. Na lista de criadores, linha sem posição, pontos ou situação mantém o que estava. Campanha nova continua precisando de nome, início e fim. O formato do envio de antes continua igual.
- Instruções novas na tela Importar dados › Leitura automática (aparecem ao gerar a chave).

| Decisão pequena | Por quê |
| --- | --- |
| A situação dos criadores só é trocada nas campanhas que aparecem em "criadores" | Antes, uma campanha enviada sem nenhuma linha de criador perdia todas as situações; num envio parcial (só o link, por exemplo) isso apagaria quem está inscrito |
| Campanha marcada "não oferecer" (ou recusada na avaliação) fica fora de "sem resumo", "sem link" e da consulta de pendentes | A gestão já decidiu não usar; a leitura não precisa gastar tempo com ela |
| Na lista da consulta, "aberta" é a que termina hoje ou depois (data de Brasília) | Mesma data usada na gravação das posições |

**Como testar:** `tests/test_campanhas.py` (3 testes novos: listas na resposta, pendentes em ordem, envio parcial). Conferência de 26/11: 348 testes passando e 1 pulado (o mesmo de antes).

### Etapa 5: crescimento do criador (plano dos passos)

Pedida pela Mariana em 23/11. Decisões de 23/11: **1A** ordem 5.1 → 5.5 (o que o criador vê fica pronto para quando o teste do app começar); **2A** na tela Conquistas, o prêmio aparece como foi aprovado (diamantes ou valor do Pix) e a situação da entrega; **3A** cursos extras liberados para vários de uma vez (por nível, grupo ou trilha), com seção "Cursos extras" na Hera Academy; **4A** IA construída com dados mínimos (só @, números e anotações; nunca telefone, CPF, Pix ou nome completo) e desligada até a Mariana colocar a chave da Anthropic no Railway; **5** textos do marco da 1ª LIVE aprovados como provisórios.

Lembrete: quase tudo aparece no app do criador, e o teste do app (passo 3.7) ainda não começou; até lá, só a gestão vê (com os dados de demonstração).

| Passo | O que entra | Situação |
| --- | --- | --- |
| 5.1 Marco da primeira LIVE | Cartão no Meu progresso (duração e dia válido), 3 perguntas de um toque, respostas na ficha e na fila, aviso à gestora | ✅ 23/11, enviado ao GitHub (commit `ac6a5b9`; detalhes abaixo) |
| 5.2 Calculadora "Onde posso chegar" | Dias escolhidos pelo criador, faixa de diamantes e nível, 3 referências fixas | ✅ 23/11, aprovada em 26/11 (detalhes abaixo) |
| 5.3 Conquistas e prêmios | Plano de 26/11 (`HERA\creator-hub\conquistas\`): 6 trilhas em cartas colecionáveis, Próximas, prêmios com a situação da entrega, gestão | Em andamento desde 26/11: etapas a (cartas), b (cálculo) e c (quem entrou antes do app e rotina diária, 29/11) d (tela do criador, 29/11), e (gestão, 30/11) e f (sininho e fila, 30/11) feitas: passo completo, não publicado (detalhes abaixo) |
| 5.4 Cursos extras | Liberação para vários de uma vez e seção na Hera Academy | ✅ 30/11, não publicado (detalhes abaixo) |
| 5.5 IA nos rascunhos | Trecho da mensagem, resumo antes do 1:1, anotações em plano de ação; só na gestão, nunca envia | Pulado por enquanto (decisão da Mariana de 30/11); volta só com pedido dela |

### Avaliação do app do criador pela Mariana (02/12/2026)

A Mariana olhou todas as telas do criador (demonstração local, no computador e no celular) e mandou 15 pontos. Decisões dela, em 02/12:

| Ponto | Decisão | Situação |
| --- | --- | --- |
| 1. Pedido de batalha: as duas datas | Menores e lado a lado | ✅ feito (`.grid-2.dates`) |
| 2. Meu plano: "Do meu jeito" | Tirar só essa opção; objetivo novo é sempre um nível; os livres antigos continuam aparecendo | ✅ feito (`engage/plan.py:add_goal`) |
| 3. Lembretes no Perfil, com "campanha nova" | Os lembretes vão para o Perfil; o lembrete novo "campanha nova" **começa ligado** (os outros continuam desligados) | ✅ feito junto com o 11 (detalhes abaixo) |
| 4. "Marquei como assistida" | 4-A: o botão saiu; o cadastro de aula aceita só link do YouTube (`web/admin.py:LessonForm`; aula antiga com outro link pode ser salva sem trocar); vídeo que não toca abre no YouTube e fica incompleta | ✅ feito |
| 5. Benefícios | Some sozinho da tela inicial e do Perfil enquanto não houver benefício ativo para o criador (`_offers_for`) | ✅ feito |
| 6. Sininho x Avisos | 6-A: o botão "Avisos" saiu da tela inicial; o aviso chega pelo sininho e o toque abre o aviso completo (`/avisos/#aviso-N`); "Avisos da Hera" fica no Perfil | ✅ feito |
| 7. Indique e ganhe na barra de baixo | No lugar de Batalhas, para quem tem o programa (`request.referral_ok`); grupo parceiro e "Fora do Indique e ganhe" continuam com Batalhas. Batalhas segue no botão da tela inicial e em Perfil › Atalhos | ✅ feito |
| 8. Dois botões de pedir batalha | Um só, o grande "⚔️ Pedir batalha oficial" | ✅ feito |
| 9. Marcar 1:1 pelo app | Todos os criadores; 1 por mês; pelo Meet, com o link enviado no grupo individual; o criador pode remarcar e cancelar; lembrete um dia antes ("Salvar na minha agenda" + sininho + fila da gestora). Decisões de 02/12: a) 30 minutos; b) marcar com 3 dias de antecedência; c) remarcar ou cancelar até 3 horas antes; d) em Perfil › Atalhos, e na tela inicial só o cartão da conversa marcada | ✅ feito, conferido pela Mariana no celular e aprovado em 02/12 (detalhes abaixo) |
| 10. Calendário de campanhas | Só as campanhas que o criador já vê (a regra de 18/11 continua) | ✅ feito, conferido pela Mariana no celular e aprovado em 02/12 (detalhes abaixo) |
| 11. "Sobre mim" no Perfil | Perguntas configuráveis em Configurações (a Mariana acrescenta depois) | ✅ feito (detalhes abaixo), esperando aprovação |
| 12. Momentos da Hera (galeria) | **Não terá** (decisão da Mariana de 02/12/2026): saiu dos próximos passos; não construir sem novo pedido | — |
| 13. Botões de inglês e espanhol | Na Academy, acima das aulas, como botões pequenos (sem o cartão) | ✅ feito |
| 14. Logo Hera no topo | Topo fixo, fundo sólido creme | ✅ feito |
| 15. Menu de baixo | Fundo bem mais sólido | ✅ feito |

- **Ordem combinada (02/12):** os ajustes rápidos (aprovados em 02/12, commit `a2e6507`); depois 11 "Sobre mim" com o 3 (lembretes no Perfil); depois 10 (calendário); depois 9 (1:1).
- **Achado na conferência e corrigido:** comentário de modelo em duas linhas (`{# … #}`) aparece como texto na tela. Havia dois na gestão desde 01/12, já publicados: um no topo das janelas da ficha e outro acima da linha do tempo. Viraram `{% comment %}`, e o teste `tests/test_ajustes_app_criador.py:test_nenhum_comentario_de_modelo_em_duas_linhas` impede que volte.
- **Testes:** `tests/test_ajustes_app_criador.py` (5) e ajustes em `test_meu_plano.py`, `test_aula_progresso.py` e `test_academy.py`. 470 testes ok, 2 pulados. Conferido no Chrome em largura de celular (390 px): pedido de batalha, tela inicial, Academy, Minhas batalhas, Meu plano e aula.
- **Na demonstração local**, Benefícios continua aparecendo porque o banco de demonstração tem cupons fictícios. Bandeiras dos idiomas aparecem como "US" e "ES" no Chrome do Windows; no celular aparecem as bandeiras.

**"Sobre mim" e lembretes no Perfil (itens 11 e 3, 02/12/2026):**
- **Sobre mim:** cartão no Perfil do app com as perguntas de Configurações → "Perguntas do Sobre mim" (`crm.AboutQuestion`; as sócias mudam o texto, o exemplo e a ordem, acrescentam e desmarcam "ativa"; a pergunta passa pelo verificador de tom). 8 perguntas padrão (`crm/about.py:DEFAULT_QUESTIONS`, criadas pela migração `crm/0022` em cada agência): como gosta que chamem, pets, o que gosta de fazer fora da LIVE, comida ou doce favorito, cor favorita, um sonho, por que decidiu fazer LIVE, mais alguma coisa. Tudo opcional, até 300 caracteres; resposta em branco apaga.
- **Quem lê (`crm.AboutAnswer`, RLS em `web/migrations/0024`):** o próprio criador, a gestora dele (ou a gestora parceira do grupo) e as sócias. Recrutadora, financeiro e analista não. Só o criador grava. Na ficha, cartão "Sobre mim" abaixo do Cadastro (aparece também a resposta de pergunta desativada depois). Apagado na anonimização (`rotina_diaria`). O antigo campo "Sobre mim" da comunidade (V2, sem uso) saiu do Perfil; o dado ficou guardado.
- **Lembretes:** saíram do Meu plano (que agora aponta para o Perfil) e ficaram em Perfil → "Lembretes do app". Novo lembrete **"Campanha nova para mim"**, ligado por padrão (`CreatorPlan.remind_new_campaign`, migração `engage/0036`, que liga também para quem já tinha plano): a rotina diária compara as campanhas que o criador vê com as da rodada anterior (`known_campaigns`; na primeira rodada só guarda) e avisa no sininho as que entraram. A rotina agora passa por todo criador com acesso ao app, mesmo sem Meu plano. Os outros 4 lembretes continuam desligados por padrão.
- **Testes:** `tests/test_sobre_mim_e_lembretes.py` (10). 480 testes ok, 2 pulados. Conferido no Chrome em largura de celular (Perfil e Meu plano).

**Segunda rodada da avaliação (02/12/2026), decisões 1 ok, 2 ok, 3-B, 4-A, 5-A:**
- **1. Topo arredondado:** o topo com o logo tem as pontas de baixo arredondadas (24 px), como o menu de baixo, que agora também fica arredondado no celular.
- **2. Ícone do Indique:** 💰 na barra de baixo e no cartão "Indique e ganhe" da tela inicial (o 🎁 fica para Benefícios).
- **3-B. Sobre mim no primeiro acesso:** depois da etapa de cadastro das boas-vindas, vem a tela `/sobre-mim/?inicio=1` ("Salvar e continuar" ou "Pular por agora", os dois seguem para o passo 3). O formulário saiu do Perfil: em Perfil › Atalhos fica "📝 Sobre mim" (`/sobre-mim/`). Na tela inicial, o cartão pequeno "📝 Conte um pouco sobre você" aparece até o criador responder alguma pergunta ou fechar no ✕ (`CreatorPrivate.about_card_closed_at`, migração `crm/0023`).
- **4-A. Onde posso chegar mais curto:** título, "Dias de LIVE até o fim de [mês]" com o controle, o resultado ("18.000 a 24.000 💎 · Nível 2") e a frase da estimativa. As 3 referências (no seu ritmo, melhor mês, próximo nível) e a explicação da conta ficam num "ver mais" fechado.
- **5-A. Resumo do mês como botão:** do dia 1 ao 10, só o botão "📊 Seu mês de [mês] ›" acima do nível; o resumo abre em `/meu-mes/` e, depois de aberto, o botão some (`CreatorPrivate.summary_seen_month`). O resumo continua em "Meses desde a entrada".
- **Testes:** ajustes em `test_sobre_mim_e_lembretes.py`, `test_resumo_do_mes.py`, `test_calculadora.py` e `test_ficha.py`. 483 testes ok, 2 pulados. Conferido pela Mariana no celular e publicado em 02/12 (GitHub em `2ba6a35`).

**Calendário de campanhas (item 10, 02/12/2026):**
- Na tela Campanhas, a troca "Lista | Calendário" (`/campanhas/?ver=calendario`). Um mês por vez, de segunda a domingo, com ‹ › para os outros meses e "Voltar para este mês". Cada dia tem um pontinho colorido por campanha aberta naquele dia; embaixo, a legenda com a cor, o nome e as datas (toque abre a campanha, como na lista). Encerradas ficam em cinza. Regras em `web/campaign_calendar.py`.
- Só as campanhas que o criador já vê: as abertas da lista (`creator_campaigns`) e as da lista "Encerradas". Sem posição, sem ranking.
- **Defeito antigo achado no teste e corrigido:** campanha interna com lista fechada de participantes (cadastrada à mão, Configurações → Campanhas → participantes) aparecia também para quem não estava na lista, porque o banco esconde do criador a participação dos outros e o app achava que a lista estava vazia. Agora a pergunta "tem lista?" é feita como sistema e devolve só o número da campanha (`engage/campaigns.py:mark_closed_lists`), na lista, no calendário, na campanha do momento, na fila e nos lembretes. Valia também para a lista "Encerradas".
- **Testes:** `tests/test_calendario_campanhas.py` (4). 487 testes ok, 2 pulados. **Tela não conferida no Chrome** (app local desligado).

**1:1 marcado pelo app (item 9, 02/12/2026; regras em `crm/meetings.py`):**
- **Gestão, tela 1:1:** "Minha disponibilidade para 1:1" (para gestora e gestora parceira): faixas por dia da semana (`MeetingSlot`, ex.: quinta das 14:00 às 16:00 → conversas de 30 min) e "Dias sem 1:1" (`MeetingDayOff`). "Marcados pelo criador no app" (`MeetingBooking`), com "Cancelar" (avisa o criador no sininho). Na ficha, aba 1:1, um aviso com a conversa marcada.
- **Criador, Perfil › Atalhos › "📅 Conversa com a Hera (1:1)"** (`/conversa/`): os dias e horas livres de quem cuida dele (gestora da carteira ou gestora parceira), de 3 dias para a frente, por 2 semanas; toque na hora marca. Marcada: "Salvar na minha agenda" (arquivo de agenda com aviso um dia antes), "Remarcar" e "Cancelar" até 3 horas antes. Na tela inicial, só o cartão "📅 Sua conversa com a Hera: qui, 05/12 às 15:00". Sem gestora, ou sem faixas cadastradas, a tela pede para falar com a Hera pelo grupo.
- **Regras:** um por mês (a conversa marcada do mês conta, mesmo já feita; cancelada não conta); uma marcada por vez; o criador nunca vê quem ocupou os outros espaços (calculado como sistema, só data e hora). Ao marcar: aviso no sininho da gestora e item na fila **"1:1 marcado pelo app"** com a mensagem **1A1-MARCADO (provisória)**: "{nome}, sua conversa com a Hera está marcada para {dia}, às {hora} 📅 O link do Meet é este: [link do Meet]. Qualquer coisa, é só chamar aqui. 💜" — a gestora cria o link no Meet, completa e marca "Enviei". Na véspera: tarefa **"1:1 amanhã às 15:00"** na fila e lembrete no sininho do criador (rotina diária, uma vez). Depois da conversa, a gestora registra o 1:1 na ficha como sempre.
- **Banco (RLS em `web/migrations/0025`):** o criador lê e marca só as próprias conversas; a gestão que enxerga o criador lê; quem edita o criador cancela; a disponibilidade só a própria pessoa e as sócias leem. Apagado na anonimização.
- **Para a Mariana revisar:** o texto da mensagem 1A1-MARCADO (menu Mensagens).
- **Testes:** `tests/test_um_a_um_pelo_app.py` (9). 496 testes ok, 2 pulados. **Telas não conferidas no Chrome** (app local desligado).
- **Depois de publicar:** cada gestora (e gestora parceira) cadastra a disponibilidade na tela 1:1; sem isso, os criadores dela veem "Nenhum dia livre".

### Etapa 6: login para as gestoras de Lunow e Impulse (02/12/2026)

- **Decisões da Mariana (02/12):** **1A** a gestora parceira vê o grupo inteiro dela, sem divisão em carteiras; **2A** as sócias continuam vendo tudo, e as gestoras da Hera deixam de ver os criadores do grupo que tem gestora parceira; **3A** ela vê as campanhas do TikTok dos criadores dela (sem avaliar campanha nova nem editar) e **confirma as batalhas oficiais dos criadores dela**.
- **Como cadastrar:** Configurações → Papéis → Adicionar: o usuário, o papel **"Gestora parceira (Lunow, Impulse)"** e o **grupo parceiro**. Sem grupo, ou com a Hera direta, o cadastro é recusado; o grupo só vale para esse papel (`web/admin.py:MembershipForm`). Para os criadores do grupo entrarem no app, o grupo precisa de "streamers deste grupo acessam o app" marcado em Grupos parceiros (regra de antes).
- **O que ela usa:** Painel (a fila do dia, com o teto do dia contado para ela), Criadores, a ficha (nota, mensagens, "Enviei", 1:1, onboarding, Hera Academy, código de acesso, restrição, saída, pedido de decisão às sócias), Onboarding, Graduação, 1:1, Campanhas (só as do TikTok, só leitura), Mensagens (leitura), Batalhas (confirma) e Dúvidas. Ela conduz os próprios 1:1 (a lista de quem conduziu não mostra a equipe da Hera).
- **O que ela não vê:** Painel das sócias, Carteiras, Teste do app, Conquistas (menu e aba da ficha), Premiações, Indicações, Hera Academy (cadastro), Cursos extras, Conteúdos, Importar, Relatórios e Configurações. Na ficha some o botão Carteira, o "Registrar prêmio", a recrutadora e o "Indicado por" (o cadastro dela não mexe nesses dois).
- **Grupo com gestora parceira:** sai das carteiras da Hera (as carteiras antigas ficam guardadas e voltam a valer se a gestora parceira for desativada); quem cobre uma gestora ausente também não vê esses criadores; a carteira automática não pega esses criadores; "quem cuida" (`Creator.current_manager`, usado nos avisos do sininho e no "Falar com a Hera" sem grupo) passa a ser a gestora parceira. Na tela Carteiras, cada grupo aparece numa linha com o nome da gestora parceira e o total de criadores.
- **Onde:** `core/access.py` (`partner_managers`, `partner_group_ids`, `partner_only`; `scoped_creators`, `can_edit_creator`, cobertura e carteira automática); banco em `web/migrations/0023_rls_gestora_parceira.py` (`hera_partner_managed`, `hera_partner_manager_of`; `hera_staff_edits` passou a receber o grupo; a versão antiga foi apagada); telas em `web/views_gestao.py` (`staff_required(partner=True)` libera a tela; sem isso, a gestora parceira recebe 403; `PARTNER_BLOCKED_ACTIONS` na ficha); menu em `templates/gestao/base.html` (`hera_partner_only`). Nome do papel: migração `core/0021`.
- **Decisões pequenas:** a gestora parceira pode pedir às sócias a decisão de manter ou encerrar (as sócias continuam decidindo); ela não tem "Hoje não trabalho" (a cobertura é das carteiras da Hera); a analista e o financeiro continuam vendo todos os criadores, como antes; a recrutadora continua vendo quem ela recrutou, mesmo de grupo parceiro.
- **Testes:** `tests/test_gestora_parceira.py` (14: banco, aplicação, telas, ficha, batalha, campanhas, Carteiras e cadastro do papel). 464 testes ok, 2 pulados (os mesmos de antes). **Telas não conferidas no Chrome.**
- **Depois de publicar:** cadastrar as gestoras de Lunow e Impulse em Configurações → Papéis; conferir na tela Carteiras se os grupos aparecem com o nome delas; conferir se a gestora parceira vê só os criadores do grupo dela.
- **Em aberto (visão):** o acesso delas é cortesia ou cobrado? Não muda nada no app.

### Carteira automática (pedido de 01/12/2026)

- **O que é:** todo criador novo da Hera que a leitura do Backstage trouxer (porta automática ou planilha) entra direto na carteira da **gestora padrão** (hoje a Ana). Muda a regra "carteira atribuída manualmente, pelas sócias" (CLAUDE.md, regra 9).
- **Decisões da Mariana (01/12):** 1A só os criadores novos (quem já estava sem carteira continua sem; as sócias distribuem em Carteiras); 2A a gestora padrão pode passar um criador da carteira dela para outra gestora, na ficha (as outras gestoras não; a escolha da gestora padrão fica com as sócias); 3B ficam fora só Lunow e Impulse, e um grupo novo entra até alguém marcar a caixinha dele.
- **Onde se configura:** Configurações → Configurações da agência → "gestora padrão dos criadores novos" (`AgencySettings.default_manager`; só gestoras ativas na lista; vazio = ninguém entra sozinho em carteira). Cada grupo parceiro tem "fica fora da carteira automática" (`PartnerGroup.outside_auto_portfolio`); a migração `core/0020` marca os grupos com "Lunow" ou "Impulse" no nome.
- **Regras (`core/access.py`: `auto_assign_new`, `can_reassign`):** só na criação do criador pela importação (`data/importer.py`); nunca para quem já teve carteira; fica de fora quem chegou sem grupo na leitura (não dá para saber se é da Hera; caso raro da planilha Task). Gestora padrão desativada = ninguém recebe. A carteira automática fica marcada (`PortfolioAssignment.automatic`, migração `crm/0021`) e a ficha mostra "automática (gestora padrão)" no histórico. "Desfazer importação" apaga a carteira junto com o criador criado pelo lote. Quando a gestora padrão passa o criador para outra, ela volta para a lista de criadores (deixa de ver a ficha).
- **Testes:** `tests/test_carteira_automatica.py` (13). 418 testes ok.
- **Conferido em produção (Mariana, 02/12):** Lunow e Impulse com a caixinha marcada; a Ana escolhida como gestora padrão.

### Ficha do criador, etapa 3: colunas equilibradas (pedido de 01/12/2026)

- **Só muda onde as coisas ficam;** regras, fila e dados iguais. Cada registro usa a mesma ação de antes em `web/views_gestao.py:creator_action`.
- **Linha do tempo com campo único** (`templates/gestao/creator.html`, `#linha-do-tempo`): seletor Nota · O criador me escreveu · Visita à LIVE · Parou de fazer LIVE · Restrição ou banimento (as três últimas só para quem edita; Restrição some com caso aberto). Um texto só (`note`; a ação `note` aceita `body` ou `note`; `case_open` aceita `opened_on` ou `date`). **"Lembrar em…"** (`remind_on`, só quem edita): depois do registro que deu certo, `_remind_from_register` cria o mesmo `Reminder` de antes, com o tipo e o texto ("Visita à LIVE: …"); nota sem texto não cria lembrete.
- **Etiquetas e filtros:** `crm/timeline.py` dá a cada linha um `kind` (nota, escreveu, visita, motivo, restricao, lembrete, mensagem, resposta, 1a1, batalha, saida, carteira, socias, risco, app, fila) e `FILTERS` (Tudo, Notas, Visitas, Motivos, Restrições, Lembretes; "O criador escreveu" entra em Notas). Filtro na tela com Alpine. Visitas, motivos e casos antigos já estavam na linha do tempo. **Lembretes abertos** no topo, com "Concluir".
- **Saíram da coluna da direita:** Lembretes, Restrição ou banimento, Visitas às LIVEs, Parou de fazer LIVE?, Tags internas, Acesso ao app e Carteira.
- **Cabeçalho:** caso aberto = chip vermelho "Restrição aberta desde dd/mm" com "Encerrar caso" (janela); tags marcadas como chips; botões Carteira, Acesso ao app (com o grupo do WhatsApp) e Tags abrem `<dialog class="sheet">` (`templates/gestao/_creator_dialogs.html`, `heraOpen` em `templates/base.html`); no celular a janela sobe de baixo. Os dados dessas janelas são calculados em todas as abas.
- **Testes:** `tests/test_ficha_colunas.py` (7); `tests/test_ficha_ajustes.py` ajustado. 450 testes ok. **Fotos não mostradas** (captura do Chrome travou); a Mariana decidiu publicar assim em 01/12 e conferiu a ficha real em produção (ok, 02/12).

### Ficha do criador: ganhos rápidos (pedido de 01/12/2026)

- **Sem regra nem cálculo novo**; só a tela da ficha (`templates/gestao/creator.html`) e funções de tela em `web/views_gestao.py` (`_header_alerts`, `_weeks_for_screen`, `_last_closed_month`).
- (1) @ com 23 px, peso médio, minúsculas, sem caixa alta (`h1.creator-handle`); selo do Tier menor (`.tier-badge.sm`). (2) Alertas por cor (`.chip red/yellow/gray`): vermelho = sem LIVE há 4 dias ou mais, caso de restrição ou banimento aberto; amarelo = cadastro pendente, não entrou no app (menos grupo parceiro sem acesso), lembrete vencido ou para hoje, sinais da semana; cinza = fase, semana, segmento, prioridade, trilha, nicho. Com o chip de "Sem LIVE", a frase cinza da fase some. (3) Gestão com fundo liso `#f4f1ec` e cartões brancos sólidos: `<html class="gestao">` (bloco `html_class` de `templates/base.html`), CSS no fim de `static/css/hera.css`; o app do criador continua com as ondas. (4) Campanhas, Prêmios, Meu plano e Hera Academy sem aulas abertas viram uma linha ("Sem campanhas · sem prêmios · …"), com "Registrar prêmio" (`gestao/_award_form.html`) e os módulos da Academy (`gestao/_academy_modules.html`) dentro dela. (5) Dia 1 a 10 sem leitura do mês: "Novembro (fechado)" com o `MonthlyResult` (sem ele, a última leitura do mês passado, "até dd/mm"). (6) Semana a semana de segunda a domingo; leitura que não cabe na semana mostra as datas reais, e a que passa de uma semana (mês importado de uma vez, caso do @thiagofranco020) diz "acumulado: chegou numa leitura só" — não dá para dividir, o Backstage manda o acumulado. (7) Onboarding no topo da coluna principal enquanto `onboarding.active`, com barras de dias válidos e horas (metas de Configurações).
- **Gestão no celular (achado na conferência):** o menu lateral virava uma faixa de ~2.300 px e alargava a página inteira; agora rola de lado dentro da faixa (`.g-layout` com `minmax(0, 1fr)`, `.g-side { min-width: 0 }`), as colunas `.cols` encolhem e campos de formulário não passam do cartão. A ficha cabe em 390 px.
- **Testes:** `tests/test_ficha_ajustes.py` (9); `tests/test_meu_plano.py` ajustado para a linha de vazios. 443 testes ok. Conferido no Chrome em 01/12 (ficha 106 da demonstração, computador e celular), esperando aprovação da Mariana para publicar.

### Hera Academy: aula concluída, incompleta ou não iniciada (pedido de 01/12/2026)

- **Decisões da Mariana (01/12):** (1) aula com link do YouTube toca dentro da tela da aula; primeiro play = incompleta, ~90% assistido = concluída; sem o botão "Marquei como assistida"; (2) aula de outro link: "Assistir a aula" = incompleta, o botão = concluída; (3) no fim do vídeo, só sugestões do mesmo canal (`rel=0`); (4) vídeo que não pode ser incorporado avisa a gestão sem quebrar a tela do criador; (5) o que já estava marcado continua concluído com a mesma data, e fila, Painel das sócias e próxima aula continuam usando só "concluída"; (6) linha compacta na ficha e coluna na lista de Criadores. Daqui para frente os vídeos são YouTube "não listado" com incorporação permitida.
- **Dados:** "concluída" continua sendo `LessonProgress` (nada mudou para quem já usava). "Começou" é a tabela nova `LessonStart` (`engage/0035`; RLS em `web/0022`: lê quem vê o criador; grava só o próprio criador ou o sistema). `Lesson.embed_error_at` e `embed_error_code` guardam o vídeo que não toca no app; somem quando o vídeo volta a tocar ou o link muda.
- **Regras** (`engage/lesson_progress.py`): `youtube_id` reconhece youtu.be, watch, embed, shorts, live e nocookie. Concluída = 90% dos **segundos diferentes** do vídeo assistidos (pular para o fim não conta; o que já assistiu fica guardado no aparelho se sair e voltar). Telas: `web/views_streamer.py` (`lesson`, `lesson_watch`, `lesson_event`), `templates/streamer/lesson.html` (player do YouTube, `youtube-nocookie.com`). A tela da aula do YouTube manda `Referrer-Policy: strict-origin-when-cross-origin` (só o endereço do site), porque o YouTube recusa tocar sem isso (erro 153).
- **Vídeo que não toca:** o criador vê "Assistir no YouTube" e "Marquei como assistida" (o caminho de outro link); a gestão recebe um aviso no sininho (sócias e Conteúdo, uma vez), na tela Conteúdos e na coluna "vídeo no app" da aula em Hera Academy.
- **Gestão:** ficha, no topo do quadro Hera Academy: "Academy: X concluídas · Y incompletas · Z não iniciadas" com barra; o clique abre a lista de aulas com estado e data (`gestao/_academy_sum.html`). Lista de Criadores: coluna Academy com o mesmo resumo, calculada de uma vez para todos (`lesson_progress.summaries`, com `academy.modules_from`); o CSV ganhou as três contagens. Conta as aulas abertas para o criador mais as que ele começou ou concluiu.
- **Testes:** `tests/test_aula_progresso.py` (15). 434 testes ok. Conferido no Chrome em 01/12 com um vídeo público do YouTube no banco de demonstração (desfeito no fim): o vídeo toca na tela do celular, o play gravou "começou" e o fim gravou "concluída" com "✅ Aula concluída" na tela; ficha e lista mostram o resumo.

### Menu "Conquistas" das sócias (pedido de 01/12/2026)

- A tela das cartas (`/gestao/conquistas/cartas/`, só Admin) entrou no menu das sócias como **Conquistas**, depois de "Teste do app". No topo, um aviso diz se as conquistas já estrearam: sem data ("falta preencher a data da estreia"), data futura ("estreia marcada para …") ou no ar ("no ar desde …").
- Teste: `tests/test_conquistas_cartas.py:test_menu_conquistas_so_para_as_socias_e_aviso_da_estreia`. 419 testes ok.

### Aulas de idiomas ao vivo na Hera Academy (pedido de 30/11/2026)

- **O que é:** a Hera tem dois grupos de WhatsApp com aulas ao vivo (Inglês e Espanhol), não gravadas. Na Hera Academy, logo abaixo da aula em destaque, entra o cartão "Aulas de idiomas ao vivo" com um botão por idioma ("🇺🇸 Inglês · entrar no grupo", "🇪🇸 Espanhol · entrar no grupo"), que abre o convite do grupo.
- **Decisões da Mariana (30/11):** 1-B todos os criadores que usam o app veem (inclusive grupos parceiros com acesso ao app); 2-A desde o primeiro acesso.
- **Onde ficam os links:** Configurações (`AgencySettings.academy_english_group_url` e `academy_spanish_group_url`, migração `core/0019`). Vazio = o botão não aparece. O app não mostra dias nem horário das aulas (palavra vetada na tela do criador); isso fica no grupo. O app não registra quem tocou no botão.
- **Como testar:** preencher um dos links em Configurações e abrir a Hera Academy como criador. Teste: `tests/test_academy.py:test_aulas_de_idiomas_ao_vivo`.

### Campanhas novas: avaliação em grupo (pedido de 30/11/2026)

- **O que é:** no quadro "Campanhas novas para avaliar" (Painel da gestora e Painel das sócias), com duas campanhas ou mais esperando, cada uma ganha uma caixinha, mais "Selecionar todas" e os botões "Com as selecionadas: Aprovar e pôr no foco / Aprovar sem foco / Não oferecer". A avaliação individual continua igual.
- **Regra (decisão A da Mariana):** cada campanha fica com o que a leitura propôs. Aprovar em grupo deixa de fora a que tem algum dos quatro campos vazio (mecânica, até que posição premia, prêmios, nível recomendado); ela continua no quadro, com a etiqueta "falta ...", para completar e aprovar sozinha. "Não oferecer" vale sempre. A que outra pessoa avaliou no meio do caminho também fica de fora (vale quem avaliou primeiro). O resumo para o criador não é obrigatório.
- **Onde:** `engage/campaigns.py` (`missing_for_bulk`, `approve_many`), `web/views_gestao.py` (`_decide_new_campaigns_bulk`, ação `campaign_bulk` no Painel e no Painel das sócias), `templates/gestao/_new_campaigns_bulk.html`. Registro no histórico com o sufixo `_grupo`. Testes em `tests/test_editada_e_avaliacao.py`.

### Tema visual Hera Agency (Canva), aplicado em 30/11/2026

- **De onde veio:** pacote `creator-hub\hera-hub-so-arte-30-11.zip` (CSS, fontes, logo, fundo de ondas, 9 páginas e 2 arquivos de código). O pacote foi montado antes do passo 5.4 e dos botões de idiomas: **os dois arquivos de código não foram copiados inteiros** (apagariam os Cursos extras e os idiomas); entrou só a parte de apresentação (etiquetas e números do Onboarding, caixinha da campanha interna e pontuações relâmpago em Campanhas, cores do app instalado). O link "Cursos extras" voltou ao menu da gestão.
- **O que mudou:** gestão com menu claro sem emojis ("Dashboard" virou "Painel", "Creators" virou "Criadores", marca "Hera Agency"), telas Criadores, Onboarding (trilha dos novatos com "Dia X de 15" e etiqueta), Graduação e Campanhas no layout do Canva; app do criador com o mesmo tema. Só tema claro.
- **Ajustes meus:** título das páginas do criador pequeno e sem maiúsculas no celular (`.app h1`, também na entrada e no primeiro acesso); logo novo na entrada, no primeiro acesso e nas boas-vindas (o "H" antigo sumia com o tema).
- **Para a Mariana decidir:** (1) "Painel" e "Painel das sócias" ficaram com nomes parecidos no menu; (2) texto branco nos botões turquesa (WhatsApp) e dourado ("Enviei", botão principal) tem pouco contraste e pode ficar difícil de ler no sol; (3) o tema escuro do celular foi desligado.

### Passo 5.1, o que mudou (Marco da primeira LIVE)

- **Meu progresso:** no topo, o cartão "Sua primeira LIVE 🎉" com "Sua primeira LIVE com a Hera durou 1h20 e contou (ou ainda não contou) como dia válido, pela regra do TikTok". Sai da leitura diária (o primeiro intervalo com LIVE, `data.engine.intervals`); com leitura de vários dias juntos, o cartão comemora sem número. Regras em `engage/first_live.py`.
- **Três perguntas opcionais, de um toque:** o que foi mais difícil (saber o que falar, vergonha, parte técnica, pouca gente, nada); como se sentiu (Gostei 😊, Mais ou menos 😐, Foi difícil 😣); com o que quer ajuda agora (o que falar na LIVE, parte técnica, como atrair público, batalhas, nada por enquanto). Textos provisórios. Depois das três: "Valeu por contar! 💜 A Hera vai ver suas respostas e te chama no grupo." Botão "Fechar".
- **Quando aparece:** até 7 dias depois da 1ª LIVE, até responder as três ou fechar; só para quem fez a 1ª LIVE até 30 dias depois da entrada (a base antiga não recebe).
- **Gestão:** aviso no sininho na primeira resposta; respostas na aba Onboarding da ficha e na linha do tempo; nos cards do novato na fila, por duas semanas: "No app, sobre a 1ª LIVE: mais difícil: … · sentiu: … · quer ajuda: …". O retorno continua no grupo individual.
- **Segurança:** tabela `engage_firstlivecheckin` (só o criador grava; a gestão que vê o criador lê; `web/migrations/0017`). Sai na anonimização da LGPD (rotina diária).

**Como testar:** `tests/test_marco_primeira_live.py` (7 testes). Conferência de 23/11: 341 testes passando e 1 pulado (o mesmo de antes).

### Passo 5.2, o que mudou (Calculadora "Onde posso chegar")

- **Meu progresso**, logo depois de "No seu ritmo": cartão **"Onde posso chegar"**. O criador escolhe, num controle deslizante, em quantos dos dias que faltam no mês pretende fazer LIVE (de 0 até os dias que faltam; começa no ritmo atual dele: os dias válidos do mês até agora, levados até o fim do mês). O app mostra "Você fecharia novembro entre X e Y 💎, no Nível Z" (ou "entre o Nível A e o Nível B"); com 0 dias, "o mês fecha com X 💎". Sempre "Estimativa pelo seu histórico, não é garantia".
- **A conta** (`web/calculator.py`): diamantes por dia de LIVE do próprio criador nas últimas 8 semanas; a faixa vai do 1º ao 3º quartil (metade dos dias dele cai dentro dela). Leitura de vários dias juntos pesa como os dias válidos do intervalo. Arredondamento igual ao "em torno de" do "No seu ritmo". A conta é refeita no celular quando o controle muda (Alpine), sem mandar nada ao servidor.
- **Três referências fixas:** no seu ritmo (a mesma projeção do cartão de cima), o melhor mês dele e o próximo nível com quanto falta.
- **Quando aparece:** com pelo menos 3 semanas de dados e 3 dias de LIVE na base, fora do D1 a D14 (a tela mostra a contagem do TikTok) e enquanto faltam dias no mês com a leitura do mês corrente.
- Nunca sugere número de dias nem horas; nunca compara com outro criador; nunca em reais.

**Como testar:** `tests/test_calculadora.py` (4 testes). Conferência de 23/11: 345 testes passando e 1 pulado (o mesmo de antes). O controle foi conferido no Chrome com os números do teste (0, 1, 3 e 8 dias); os criadores de demonstração com login não têm leitura do mês corrente, por isso a calculadora não aparece para eles no computador da Hera.

### Passo 5.3, Conquistas e prêmios (em andamento)

A especificação é a pasta `HERA\creator-hub\conquistas\` (fora do repositório): "Conquistas e prêmios - plano para o Claude Code.md" (regras), "Conquistas - cartas colecionáveis (design).md" (visual), `catalogo-conquistas.json` e `cartas-referencia.html` (todas as cartas desenhadas). Plano aprovado pela Mariana em 26/11, com as recomendações: (1) endereço para troféu e placa preenchido pelo próprio criador no Perfil quando tiver prêmio físico a receber, lido só por sócias e financeiro; (2) "80 mil num mês" fica separado do Nível 3, junto com a pendência dos 250 mil e 500 mil; (3) troféu, placa e prêmio de Indicações abrem pedido às sócias e o criador só vê depois de aprovado; (4) recorde pessoal dos antigos só depois de 3 meses fechados no app; (5) placa de quem entrou antes do app também vai às sócias, que recusam se já foi entregue; (6) fontes da carta guardadas no app.

**Decisão da Mariana de 29/11 (B): juntar numa carta só.** Os 250 mil e 500 mil em um mês coincidem com o início dos Níveis 5 e 7, e os 80 mil num mês com o Nível 3: quem chega lá ganha só a carta do nível. A chave "juntar marco … com o início de um nível" em Configurações passou a vir ligada (`core/migrations/0017`, que também liga nas agências que já existem); desligada, as cartas voltam separadas. A Graduação não muda (é regra do TikTok). Se os números dos Tiers mudarem e deixarem de coincidir, os marcos voltam a aparecer sozinhos. Testes em `tests/test_conquistas_calculo.py`; conferência de 29/11: 369 testes passando e 2 pulados (Playwright não instalado; o teste do 1:1, porque 29/11 é domingo).

Etapas: a carta; b cálculo e gravação; c concessão inicial dos antigos; d tela do criador; e gestão; f sininho.

**Etapa a (cartas), 26/11:**
- `engage/achievement_cards.py`: catálogo visual (número, legenda, etiqueta, recorte das ondas) e as contas da carta (tamanho da letra pela quantidade de caracteres, metal e numeral romano pelo grupo de Configurações, divisas, cor do Diamante I a VI, recorte seguinte para conquista nova, número curto do recorde).
- `templates/_carta.html` (o componente) e `_carta_defs.html`; `static/css/conquistas.css` reproduz `cartas-referencia.html` (prefixo `cq-`); estados conquistada, próxima em cinza e antes do app; animação de carta nova (desligada para quem pede menos movimento).
- Imagens oficiais copiadas sem mudança para `static/conquistas/`; fontes Sora e Montserrat (licença livre) em `static/fonts/`. O modelo base ganhou o bloco `extra_head`, para o CSS das cartas carregar só onde há carta.
- Tela de conferência só das sócias: `/gestao/conquistas/cartas/` (todas as cartas e os estados, na ordem da referência).

| Decisão pequena | Por quê |
| --- | --- |
| Padrinho/Madrinha sem escolha no perfil: legenda "PADRINHO/A" | "PADRINHO/MADRINHA" passa dos 12 caracteres da legenda; texto provisório, vai para a revisão |
| Nível acima do 10 (se Configurações tiver): recorte pela lista, Diamante com a cor do VI | O catálogo vai até o Nível 10 |

**Como testar a etapa a:** `tests/test_conquistas_cartas.py` (7 testes). Conferido no Chrome lado a lado com `cartas-referencia.html` (iguais). Conferência de 26/11: 355 testes passando e 1 pulado (o mesmo de antes).

**Etapa b (cálculo e gravação), 26/11:**
- Tabela nova `engage_achievement` (`Achievement`): uma linha por conquista, com a data, o mês, o recorte da carta e, nas que se repetem, quantas vezes ("1 milhão de novo") e o valor (recorde). **Nunca apagada:** o cálculo só cria ou atualiza para cima. Segurança no banco (`web/migrations/0018`): o criador lê as dele, a gestão lê as que vê, só o sistema grava e apaga (nem as sócias apagam pelo app).
- Configurações (`AgencySettings`, migração `core/0016`): data da estreia (vazia = nada é calculado), marcos de Melhor mês e de Indicações, e a chave de juntar marco com início de nível (desligada).
- Regras em `engage/achievements.py` (`facts_for` diz o que os dados sustentam; `apply` grava; `compute_agency` faz a agência inteira, lendo Configurações e o início dos dados uma vez só):
  - Começo: 1ª LIVE, 5 dias válidos (pelo número de Configurações) e 14 dias (a mesma conta do Meu progresso), só para quem entrou depois do início dos dados; Graduação uma só (Ouro no lugar quando o mês tem o início do grupo Ouro ou mais); "80 mil num mês" no primeiro mês depois da janela, para quem não graduou.
  - Níveis: o primeiro mês fechado em cada nível (subir dois de uma vez conta os dois); Domínio com 3 meses fechados no nível ou acima, sem precisar ser seguidos.
  - Melhor mês: marcos de Configurações, "1 milhão de novo" (a partir do 2º mês) e recorde pessoal (precisa ter passado um mês anterior; para quem entrou antes do app, só com 3 meses fechados no app).
  - Tempo de casa: 1, 3, 6, 12, 18 e 24 meses e depois um por ano, da data de entrada (dia que não existe no mês cai no último dia).
  - Indicações: indicações válidas somadas (data = dia da validação) e Padrinho/Madrinha quando um indicado fecha os 14 dias; grupo parceiro fica de fora.
- **Ainda não está ligado na rotina diária:** isso entra na etapa c, junto com a regra de quem entrou antes do app. Nada foi gravado nos dados de demonstração.

| Decisão pequena | Por quê |
| --- | --- |
| Domínio a partir do Nível 2 | Todo mês fechado está no Nível 1 ou acima: o Domínio do Nível 1 seria igual a 3 meses de casa |
| Data das conquistas de mês fechado = último dia do mês | É o dia em que o mês fechou; a data da leitura que trouxe o fechamento pode variar |
| Recorde pessoal só quando passa um mês anterior | No primeiro mês com a Hera o melhor mês é o único: ainda não é recorde |
| Subir dois níveis de uma vez dá as duas conquistas | O criador passou pelo nível de baixo no caminho |

**Como testar a etapa b:** `tests/test_conquistas_calculo.py` (13 testes) e o teste novo de isolamento em `tests/test_isolation.py`. Conferência no banco de demonstração, só lendo: 442 criadores em 5,6 s, sem erro.

**Etapa c (quem entrou antes do app e rotina diária), 29/11:**
- **Quem entrou antes do início dos dados (outubro de 2026)** recebe, sem data e com o selo "antes do app", os níveis e o tempo de casa conquistados antes da data da estreia (`engage/achievements.py:before_app_codes`). Os níveis vão até o mais alto dos meses fechados antes da estreia (subir dois de uma vez conta os dois, então os de baixo entram juntos). Os três marcos do começo não valem para essas pessoas (já era assim na etapa b).
- **Depois da estreia, todo mundo ganha com a data**, inclusive quem entrou antes do app (ex.: o Nível 8 fechado em dezembro, "1 ano de Hera" no dia certo).
- **Quem entrou depois do início dos dados** tem tudo com a data, mesmo o que conquistou antes da estreia.
- **Rotina diária** (`rotina_diaria`, 6h): chama `achievements.daily`, que **só calcula a partir da data da estreia em Configurações** (campo "conquistas: data da estreia"; vazio ou no futuro = nada é gravado). Roda depois do Indique e ganhe, porque a trilha Indicações usa as indicações validadas.
- Selo e data gravados não mudam depois (nunca apaga nem reescreve).
- **Fica para depois:** o aviso no sininho e o item na fila (etapa f; o que for anterior à estreia não avisa); os troféus e placas já entregues antes do app e os marcos antigos de Melhor mês com print, que a gestão registra na ficha ("Registrar marco antigo", etapa e).

| Decisão pequena | Por quê |
| --- | --- |
| "Até o nível atual" = o nível mais alto dos meses fechados antes da estreia | Quem caiu de nível em novembro já chegou ao nível de outubro: a conquista nunca some |
| Melhor mês dos meses nos dados (outubro em diante) fica com a data, mesmo para quem entrou antes do app | O plano põe no selo só níveis e tempo de casa; o mês está nos dados e a data é certa |
| Domínio do Nível entra no selo quando é anterior à estreia | É da trilha Níveis |

**Simulação da estreia no banco de demonstração (29/11, desfeita no fim, nada gravado):** Agência Hera, 360 criadores com 1.434 conquistas, 1.111 com o selo "antes do app" (297 criadores), 9,1 s; Semana real, 81 criadores com 292 conquistas, 206 com o selo, 2,6 s.

**Como testar a etapa c:** `tests/test_conquistas_antes_do_app.py` (6 testes).

**Etapa d (tela do criador), 29/11:**
- **Tela "Conquistas e prêmios"** (`/conquistas/`; regras em `engage/achievement_screen.py`, tela em `templates/streamer/achievements.html`): as conquistas por trilha (Começo, Níveis, Melhor mês, Tempo de casa, Indicações, Especial), cada carta com o nome e, embaixo, a data, o mês (conquista de mês fechado) ou "Antes do app"; as "antes do app" vêm primeiro, na ordem natural da trilha. Carta nova (a partir da estreia) entra com a animação uma vez por aparelho.
- **Próximas** (`upcoming`): no máximo 3, em cinza, uma por trilha, na ordem Começo, Níveis, Melhor mês, Tempo de casa, Indicações; nunca diz quanto falta. O troféu e a placa aparecem embaixo do nome (`PRIZE_HINTS`/`PLAQUE_MARKS`, provisório até a etapa e); prêmio de Indicações nunca aparece antes.
- **Prêmios:** os prêmios do criador **já aprovados pelas sócias**, com o que ganhou, a campanha, o valor (Pix ou diamantes) e "A Hera vai entregar" ou "Entregue em …". Esperando as sócias ou não aprovado não aparece.
- **Entrada:** cartão "🏅 Conquistas" no Meu progresso, logo depois do Meu plano (as 3 mais recentes, ou as Próximas para quem ainda não tem nenhuma), e atalho no Perfil. **Tudo só a partir da data da estreia em Configurações**; antes, a tela dá 404 e nada aparece.
- **Perfil:** quem participa do Indique e ganhe escolhe "Padrinho", "Madrinha" ou "Padrinho/Madrinha" para a carta de Indicações (`CreatorPrivate.godparent`).
- **Banco:** `crm_award.approved_on` (gravado quando as sócias aprovam, `web/panel.py:decide`; preenchido para os prêmios já aprovados em `crm/migrations/0019`) e a política nova `crm_award_select_own` (`web/migrations/0019`): **o criador lê só o próprio prêmio aprovado**, sem gravar, mudar nem apagar. Muda o que a regra 30 do CLAUDE.md dizia ("o criador nunca lê"), pela decisão 2A de 23/11.
- Uso da tela entra no Teste do app como área "Conquistas".
- Textos provisórios em `HERA\creator-hub\Textos das conquistas - passo 5.3 (para revisar).txt`.

| Decisão pequena | Por quê |
| --- | --- |
| Melhor mês só entra nas Próximas depois do primeiro mês fechado com o primeiro marco da lista (250 mil) | Para quem está no Bronze, "750 mil num mês" não faz sentido agora (o plano pede a próxima "que faz sentido") |
| Nas Próximas, nada de nível nos 14 dias do novato; o Nível 2 aparece logo depois | Plano: "o Nível 2 aparece logo depois da contagem dos 14 dias" |
| Contagem dos 14 dias some das Próximas quando os 14 dias passam | "O que deixou de ser possível some sem aviso" |
| No último nível, a próxima é o Domínio dele | Para a trilha não ficar vazia |
| Animação da carta nova lembrada no aparelho (navegador), não no banco | Não precisa de tabela nova; no pior caso, a animação passa de novo em outro aparelho |

**Conferência de 29/11:** 383 testes passando e 2 pulados (os mesmos). No Chrome, com 3 criadores de demonstração (estreia ligada só para a conferência e desfeita no fim): tela, Próximas, Prêmios vazio e cartão do Meu progresso. Prêmio aprovado só conferido pelos testes (os criadores de demonstração não têm prêmio).

**Como testar a etapa d:** `tests/test_conquistas_tela.py` (7 testes) e `tests/test_isolation.py` (prêmios do criador).

**Etapa e (gestão), 29 e 30/11** (regras em `engage/achievement_admin.py`):
- **Prêmio de cada conquista** (`prize_for`): Troféu de graduação; Troféu Ouro (Graduação no Nível Ouro ou o primeiro nível do grupo Ouro, **um só por criador**); placa nos marcos de Configurações (`achievements_plaque_marks`, padrão 250 mil, 500 mil, 1 milhão e 3 milhões; o marco que juntou com um nível dá a placa na carta do nível); Pix nos marcos de Indicações com valor em Configurações (`achievements_referral_prizes`, **vazio até as sócias decidirem**).
- **Rotina diária** (`ensure_prizes`, depois do cálculo): para cada conquista com prêmio que ainda não tem, abre o pedido "premiacao" às sócias (decisão 3) e avisa as sócias uma vez com o total. Vale também para quem recebeu "antes do app" (decisão 5): o pedido diz que o prêmio pode já ter sido entregue.
- **Prêmios de conquista reaproveitam as Premiações do passo 4.6** (`crm.Award` com `achievement` e os tipos novos `trofeu` e `placa`): mesma aprovação no Painel, mesma tela Premiações, a fila traz a entrega dos diamantes e o Pix (PIX-01/PIX-02). Troféu e placa: as sócias ou o financeiro marcam "Entregue" em Premiações, que mostra o **endereço** (só para eles). O custo por campanha deixa os prêmios de conquista de fora.
- **Endereço** (`crm.ShippingAddress`, decisão 1): o criador preenche no Perfil, que só mostra o formulário quando há troféu ou placa aprovado e não entregue. RLS igual à do Pix: só ele grava; leem ele, sócias e financeiro. Apagado na anonimização.
- **Aba "Conquistas" na ficha**: as cartas (só leitura), os prêmios das conquistas com a situação e, para troféu e placa esperando as sócias, "Já foi entregue antes do app, em …" (`mark_old_delivery`; aprovado, o criador vê "Entregue em …"); **Propor conquista especial** (nome, texto, número até 3, legenda até 12, prêmio opcional em diamantes; a carta muda ao vivo enquanto digita; passa pelo verificador de tom); **Registrar marco antigo** (Melhor mês ou Graduação de antes do início dos dados, mês, entrega antiga opcional, "guardei o print no meu drive" obrigatório); **Pedidos às sócias**; **Fora do Indique e ganhe**.
- **Conquista especial e marco antigo** (`engage.AchievementRequest`, pedido "conquista" no Painel): aprovado, `on_decided` grava a conquista como sistema (especial: trilha Especial, com o texto embaixo do nome no app; marco: com a data do fim do mês, e o marco que juntou com um nível vira a carta do nível) e o prêmio já aprovado (diamantes da especial; placa ou troféu do marco, já "Entregue" quando a gestão informou a data).
- **Fora do Indique e ganhe** (`crm.ReferralExclusion`): só as sócias, sempre com motivo; nota na linha do tempo e AuditLog. `crm/referrals.py:eligible` passa a considerar a marcação: some para o criador a área Indique e ganhe, o atalho do Meu progresso, a escolha Padrinho/Madrinha e a trilha Indicações (nem conquista nem prêmio novo). Grupo parceiro continua de fora sem marcação.
- **Banco** (`web/migrations/0020`): endereço como o Pix; a marcação lida por quem vê o criador (o próprio criador também, para o app esconder a área; a tela não mostra) e gravada só pelas sócias; os pedidos de conquista lidos pela gestão que vê o criador, propostos por quem edita e mudados só pelas sócias e pelo sistema; o criador nunca lê.

| Decisão pequena | Por quê |
| --- | --- |
| O print do marco antigo fica no drive da gestora (o app só marca "guardei o print") | O mesmo da decisão do 1:1 de 19/11: não existe envio de arquivo no app |
| Prêmio de conquista dentro das Premiações do 4.6 | Mesma aprovação, entrega, fila e tela; nada novo para as sócias aprenderem |
| "Fora do Indique e ganhe" não mexe no bônus já calculado das indicações antigas | O plano fala da área, da trilha e dos prêmios dela; bônus do regulamento é outra decisão |
| Prêmio de Indicações em Pix, vazio até as sócias preencherem | O plano diz "valores decididos pelas sócias" e não dá número |
| Troféu Ouro um só por criador | Plano: "Graduação no Nível Ouro: só o Troféu Ouro (não envia os dois)" |
| Reconhecimento de 1 ano em diante sem nada no app por enquanto | Não é prêmio com valor; pode entrar com o sininho (etapa f) |

**Conferência de 30/11:** 392 testes passando e 2 pulados (os mesmos). No Chrome (sessão da gestão já aberta no computador da Hera, só leitura): aba Conquistas da ficha com as cartas, os quadros e a carta da conquista especial mudando ao vivo ("2" e "ANOS DE 1:1"); o campo do mês do marco estava estreito e foi corrigido. Estreia ligada só para a conferência e desfeita no fim.

**Como testar a etapa e:** `tests/test_conquistas_gestao.py` (9 testes).

**Etapa f (sininho e fila), 30/11** (regras em `engage/achievement_admin.py`, "sininho e fila"):
- **Sininho do criador** (`notify_new`, rotina diária depois do cálculo e dos prêmios): uma conquista nova = "Conquista nova: Nível 5 🏅"; várias no mesmo dia = um aviso só ("2 conquistas novas 🏅", com os nomes). **Só as conquistas a partir da data da estreia**: as "antes do app" e as anteriores à estreia aparecem na tela sem aviso. `Achievement.notified_at` evita repetir; recorde novo e mais um mês de 1 milhão (a mesma carta atualizada) avisam de novo.
- **Fila da gestora** (plano: "entra no rodízio dos 4 dias"): no item do rodízio, a conquista nova ainda sem parabéns vem antes das outras opções (`web/services.py:_pick_rotation`, `fresh_for_message`): título "Conquista nova 🏅" e a mensagem **CONQ-NOVA** (provisória, na biblioteca, editável em Mensagens). Vale por até 30 dias depois da conquista e sai com o "Enviei" dessa mensagem. Nos 14 primeiros dias o rodízio não entra (o roteiro do onboarding cuida do novato).
- Mensagem nova carregada por `engage/migrations/0033` (só cria o que falta).

| Decisão pequena | Por quê |
| --- | --- |
| A conquista não cria item próprio na fila: vira a mensagem do rodízio | O plano diz "entra no rodízio dos 4 dias"; assim não soma mensagem nem passa do teto |
| Parabéns oferecido por até 30 dias | Depois disso deixa de ser novidade |
| Várias conquistas no mesmo dia: um aviso só | Plano: não chegarem vários avisos de uma vez |

**Como testar a etapa f:** `tests/test_conquistas_avisos.py` (5 testes) e `tests/test_fila_do_dia.py` (conquista nova no rodízio).

**Passo 5.3 completo (etapas a a f) em 30/11, ainda não publicado.** Para estrear: publicar, conferir os textos provisórios (`HERA\creator-hub\Textos das conquistas - passo 5.3 (para revisar).txt`), decidir os prêmios de Indicações em Configurações e preencher "conquistas: data da estreia". Na primeira rotina depois da estreia, quem entrou antes do app recebe as cartas "antes do app" e as sócias recebem os pedidos de troféu e placa (na demonstração seriam ~1.100 cartas; os pedidos dependem de quem já está no Nível 4 ou acima).

### Passo 5.4, o que mudou (Cursos extras)

Pedido pela Mariana em 30/11 ("pode dar sequência na próxima etapa"), pela decisão 3A de 23/11. Regras em `engage/extra_courses.py`.
- **Tela nova "Cursos extras"** (`/gestao/academy/cursos-extras/`, no menu logo abaixo de Hera Academy; sócias e gestoras): escolhe o curso extra (módulo com "Só com liberação da gestão") e os filtros **nível** (de/até, pelo Tier do último mês fechado), **grupo**, **trilha** e **nicho**; "Ver quem recebe" mostra quantos e quais @ recebem agora e quantos já tinham; "Liberar para N criadores" cria as liberações de uma vez. A sócia vê a agência inteira; a gestora, só a carteira dela (e o banco barra liberar fora dela).
- **Lotes** (`engage.ExtraReleaseBatch`, `ModuleRelease.batch`): histórico com curso, filtros em texto, quantos, quem e quando; **Desfazer** (quem criou o lote ou uma sócia) tira o curso do app de quem recebeu naquele lote; as aulas assistidas ficam e a liberação feita na ficha não é tocada.
- Quem recebe ganha o aviso "Um curso extra abriu para você na Hera Academy" e uma nota na linha do tempo, como na liberação pela ficha.
- **App do criador:** seção própria **"Cursos extras"** ("Liberados pela Hera para você"), depois dos módulos. Sem liberação o curso continua sem aparecer (decisão de 18/11).
- **Banco** (`web/migrations/0021`): o lote é lido e criado por sócias e gestoras da agência; desfeito só por quem criou ou por uma sócia; o criador não lê.

| Decisão pequena | Por quê |
| --- | --- |
| Nicho entra nos filtros, além de nível, grupo e trilha | A visão diz "temas por nicho" |
| A liberação vale para quem está no filtro no dia (não segue sozinha quem entrar depois) | É "liberar para vários de uma vez" (3A); uma regra permanente seria outra decisão |
| Público do módulo (grupos, Tiers, parceiras em Hera Academy) não entra na conta de quem recebe | Os cursos extras são para quem a gestão escolhe; o filtro desta tela já faz esse papel |
| Desfazer não avisa o criador | Tirar um curso sem explicação no app pareceria punição; a conversa fica com a gestora |

**Conferência de 30/11:** no Chrome (sessão da sócia já aberta), a tela com o curso extra de demonstração e os grupos Ouro e Diamante mostrou 22 criadores; nada foi liberado.

**Como testar:** `tests/test_cursos_extras.py` (4 testes).

### Ajustes de 23/11: mensagem editada e campanha nova avaliada pela gestora

Decisões da Mariana de 23/11: **1-B** a gestora pode editar a mensagem pronta antes de enviar; o envio fica marcado "editada" e o **motivo é opcional**; **2-A** a campanha nova da plataforma é avaliada **pela gestora (Dashboard, leitura da manhã) ou por uma sócia (Painel)**, vale quem avaliar primeiro (muda a decisão 2B de 22/11, em que só as sócias aprovavam).

**Mensagem editada:**
- **Card da fila do dia:** ícone de lápis ao lado do copiar. A mensagem vira uma caixa de texto; "Copiar" e "Enviar no WhatsApp" passam a usar o texto editado (com grupo, o link continua sem texto e a gestora copia). Aparecem o motivo (lista: corrigir uma informação, ajustar o tom, situação específica deste criador, outro) e um detalhe, os dois opcionais, e o botão "Voltar ao texto pronto". Na **aba Mensagens da ficha**, o mesmo, pelo botão "Editar".
- **Aviso enquanto edita** (`/gestao/mensagens/verificar-tom/`): o que a edição trouxe de palavra vetada nas mensagens (verificador de tom), "ranking" ou @ de outro criador. Só avisa; o que já estava no texto pronto não vira aviso.
- **"Marcar como enviada":** compara com o texto pronto (ignora espaço no fim das linhas). Se mudou, grava `Contact.edited`, `original_body`, `edit_reason` e `edit_note` (migração `crm/0018`). A resposta mostra "Enviei ✓ registrado (editada)".
- **Ficha (linha do tempo):** "Enviei: CÓDIGO · editada (motivo)", com "ver o texto pronto (antes da edição)".
- **Painel das sócias › Mensagens editadas** (`web/panel.py:edited_messages`): os envios editados dos últimos 7 dias (criador, quem enviou, antes e depois, motivo, ⚠️ quando a edição trouxe palavra vetada, ranking ou @ de outro criador) e as **mais editadas** dos últimos 30 dias ("editada X de Y envios"). No sorteio da semana, a etiqueta "editada".

**Campanha nova avaliada pela gestora:**
- **Dashboard:** quadro "Campanhas novas para avaliar" no topo (gestora e sócias; só aparece quando há campanha esperando), com os campos que o Claude propôs, quantos da carteira dela estão na leitura e os botões **Aprovar e pôr no foco**, **Aprovar sem foco** e **Não oferecer** (`/gestao/campanhas/avaliar/`; financeiro e conteúdo não avaliam).
- **Painel das sócias:** os mesmos três botões; e "Avaliadas nos últimos 14 dias", com quem avaliou e o botão **Reabrir** (a campanha volta para "aguardando", sai do app e do foco). Regras em `engage/campaigns.py` (`approve(..., focus=)`, `recently_decided`, `reopen`); rótulos da avaliação sem "sócias" (migração `engage/0029`).
- O aviso do sininho da leitura de campanhas aponta para o quadro do Dashboard.

**Como testar:** `tests/test_editada_e_avaliacao.py` (10 testes). Conferência de 23/11: 334 testes passando e 1 pulado (o mesmo de antes).

### Passo 4.1, o que mudou (Painel das sócias)

Decisões da Mariana de 19/11: **bônus, receita e a simulação de compra de moedas ficam fora do app** (as colunas de bônus da Task continuam ignoradas); **sorteio de 5 "Enviei" por semana no total, espalhados entre as gestoras**.

**Gestão › 👑 Painel das sócias** (`/gestao/painel/`, só Admin; regras em `web/panel.py`), nesta ordem:
- **Aprovações:** pedidos esperando, com "Manter" e "Encerrar" e uma observação; as últimas decisões. A decisão vai para a linha do tempo da ficha e a gestora recebe aviso.
- **Resultado do mês:** conta inteira, só a Hera e cada grupo parceiro: criadores, quem fez LIVE, diamantes do mês, comparação com o mesmo ponto do mês passado, projeção do fechamento e o mês passado.
- **Execução da gestão (últimos 7 dias), por gestora:** fila concluída (com a referência de 90%), mediana de dias até o 1º "Enviei" para o novato, Enviei e Respondeu da semana, 1:1 do mês com Diamante e potencial de graduação (e quem falta), dias sem trabalhar no mês.
- **Sorteio da semana:** 5 "Enviei" da semana anterior; "Conferi: estava lá" ou "Não encontrei", com observação; resumo das semanas anteriores.
- **Funil do onboarding** por mês de entrada (6 meses), **Retenção** (90 dias: saída nos 15 primeiros dias com a faixa de 10% e 20%, encerramentos decididos pelas sócias, motivos de saída), **Graduação** (bateram a marca, no ritmo, precisam acelerar, último mês da janela), **Base por nível** (grupos e quem subiu ou desceu de Tier), **Hera Academy** (quem assistiu a cada módulo; novatos que viram o 1º módulo antes da 1ª LIVE), **Batalhas** (por semana, com a faixa de 6 e 3; batalhas oficiais do mês), **Recrutamento** (por recrutadora: entraram, fecharam os 14 dias, saíram nos 15 primeiros dias, graduaram) e o espaço de **Premiações e indicações** (passos 4.6 e 4.7).

**Na fila do dia:** os itens de encerramento (até o D14, D15 e o último passo da régua sem LIVE) ganharam **"Pedir decisão às sócias"**, com observação. Depois do pedido, o item mostra "aguardando as sócias". Um pedido em aberto por criador. As sócias recebem aviso no sininho.

**Rotina das 6h:** tira o retrato da fila de cada gestora (`QueueDay`, só os criadores com mensagem) e, na segunda, faz o sorteio. O painel também sorteia ao abrir, se o da semana ainda não existir.

**Segurança:** `crm_approvalrequest` (a gestão que vê o criador lê o pedido; quem edita o criador pede; só as sócias decidem e apagam; o criador nunca lê), `crm_sentcheck` e `crm_queueday` (só as sócias e a rotina). Migração `web/0010_rls_painel_das_socias.py`.

**Como testar:** `tests/test_painel.py` (10 testes). No computador da Hera, entre como `admin@hera.demo` → Painel das sócias.

**Conferência (19/11):** 269 testes passando e 1 pulado (o mesmo de antes), já com a correção das batalhas. Aberto no Chrome com o banco local: o painel carregou em cerca de 5 segundos com 442 criadores. Duas correções feitas na conferência: o título do sorteio (agora "de 09/11 a 15/11") e as batalhas por semana. Elas pegavam semanas antigas e uma semana inflada quando o mês inteiro chegava numa importação só; agora entram só as 4 últimas semanas com leitura diária.

**Decisões pequenas do 4.1:**

| Decisão | Motivo |
| --- | --- |
| Fila concluída = mensagens da fila das 6h com "Enviei" ou "Adiar" no mesmo dia | "O dado mudou" (o criador abriu LIVE) não dá para medir no mesmo dia; os dias de ausência da gestora não entram |
| O retrato da fila guarda só os IDs dos criadores com mensagem | O necessário para a conta; o texto e o motivo continuam só na fila |
| Sorteio: uma gestora de cada vez, em ordem aleatória, até 5 | Decisão da Mariana: 5 no total, espalhados entre as gestoras |
| Projeção do fechamento = diamantes até ontem ÷ dias passados × dias do mês | A mesma conta do ritmo; diz "estimativa, não é garantia" |
| "Ficou depois do D15" conta só quem já passou do 15º dia | Quem ainda está nos 15 dias não pode contar como saída nem como permanência |
| Batalhas por semana só com semanas de leitura diária | Leitura que cobre mais de uma semana jogaria tudo numa semana só |
| O Relatórios continua para as gestoras | Cada gestora vê a própria carteira lá; o painel é das sócias |

### Passo 4.2, o que mudou (1:1 com o modelo novo)

Decisão da Mariana de 19/11: **o print não é enviado ao app.** A gestora guarda o print no drive dela e só marca no app "Guardei o print da conversa no meu drive". Assim não há armazenamento de arquivos nem custo novo.

**Registro do 1:1 (ficha › aba 1:1):** data, **canal** (ligação, vídeo, áudio ou mensagem), **quem conduziu** (vem quem registra; dá para trocar por outra gestora ou sócia), **bloco 1 preenchido pelo sistema** (diamantes, horas, dias válidos e batalhas até ontem; o mesmo ponto do mês passado, quando há leitura daquele dia; o mês passado fechado com o Tier), blocos 2 a 5, plano com quem faz e até quando, próximo 1:1, **anotações** e a marca do print. A média de espectadores fica de fora: só existe na leitura detalhada por criador, que ainda não chega. O texto antigo do bloco 1 falava em "% da meta" e saiu.

**Completo = canal, blocos 1 a 5, pelo menos 2 ações, próximo 1:1 marcado e o print guardado** (`OneOnOne.missing`). Ao salvar, a tela diz o que falta. O histórico mostra o canal, quem conduziu, o print, as anotações e o que falta.

**Tela nova Gestão › 🤝 1:1** (`/gestao/1a1/`, a carteira de quem vê; regras em `crm/one_on_one.py`): quem precisa de 1:1 todo mês (grupo Diamante e potencial de graduação), com o último 1:1 completo, o próximo marcado e a situação (em dia, passou de 30 dias, nunca teve 1:1 completo); os próximos marcados; os atrasados.

**Fila do dia:** item novo "1:1 do mês" (bloco 2, tarefa) para Diamante e potencial de graduação sem 1:1 completo há 30 dias ou mais e sem 1:1 marcado. O "1:1 atrasado" continua. O painel das sócias passou a contar só 1:1 completo.

**Como testar:** `tests/test_um_a_um.py` (7 testes). No computador da Hera, entre como `gestora1@hera.demo` → 🤝 1:1 e abra um criador.

**Conferência (19/11):** 276 testes passando e 1 pulado (o mesmo de antes). A agenda e o formulário foram abertos no Chrome com o banco local. Um teste antigo (`test_views`) foi atualizado para o modelo novo (canal, 2 ações e print).

**Decisões pequenas do 4.2:**

| Decisão | Motivo |
| --- | --- |
| Pelo menos 2 ações para o 1:1 contar | A visão pede "plano com 2 a 3 ações" |
| "No mesmo ponto do mês passado" só aparece com a leitura daquele dia do mês passado | É fato, não estimativa; com a leitura diária, passa a aparecer sempre a partir do mês seguinte |
| O "1:1 do mês" não entra para quem já tem 1:1 marcado | Já está combinado; se a data passar, entra o "1:1 atrasado" |
| Quem conduziu pode ser uma gestora ou uma sócia ativa | Às vezes a sócia conduz o 1:1 de um criador Diamante |
| O 1:1 continua só na gestão | Visão: o registro não aparece no app do criador |

### Passo 4.3, o que mudou (itens do mês na fila)

Decisões da Mariana de 19/11: **"menos constante" = menos dias válidos no mês que fechou do que no anterior**; **o sinal de risco marcado pela gestora vale 30 dias**. Regras em `web/month_items.py`.

- **Resumo do mês (dias 1 a 7):** do dia 1 ao 5, quem foi menos constante (MES-APOIO); nos dias 6 e 7, os constantes (MES-PARABENS). Quem fez mais LIVE (horas, dias ou batalhas) e recebeu menos diamantes recebe a 2.5 do Playbook (APO-05). Item sem "Enviei" segue até o dia 7. Fica de fora quem não fez LIVE no mês (a régua cuida) e quem está nos 14 dias (o roteiro cuida). Sem números no WhatsApp: a mensagem aponta para o app.
- **Nível novo (dias 1 a 7):** quem subiu de Tier no mês que fechou recebe NIVEL-NOVO no lugar do resumo.
- **Quase lá (últimos 7 dias do mês):** os avisos "perto do próximo Tier" e "perto de graduar" (85% ou mais) viram mensagem com prioridade 1 (QUASE-NIVEL, QUASE-GRAD), uma por semana. Fora da última semana, os avisos continuam como antes. "Perto de prêmio de campanha" entra no 4.5.
- **Módulo concluído:** quem terminou todas as aulas de um módulo nos últimos 3 dias (MODULO-OK, com a próxima aula aberta).
- **Sinais de risco dos criadores Diamante** (Playbook, seção 5): pelos números (queda de 30% ou mais; horas abaixo de 70% ou 2 dias válidos a menos que a média das 3 semanas anteriores; batalhas abaixo da metade da média, quando a média é 3 ou mais; nenhum fã novo com 5h ou mais de LIVE) e pela conversa (quadro novo na ficha: demorou a responder, mudou o tom, falou de outra agência, reclamou de algo; o mesmo tipo marcado duas vezes conta uma). Um sinal: aviso na ficha. Dois ou mais: item "Diamante com N sinais de risco" na fila (prioridade 1, conversa em até 48 horas), aviso às sócias pela rotina diária (um por criador a cada 7 dias) e a lista "Diamante em risco" no topo do painel das sócias. Os sinais marcados entram na linha do tempo.
- **6 mensagens provisórias** na biblioteca (etapa "Itens do mês"; migração `engage/0026`). Revisão: `HERA\creator-hub\Mensagens do passo 4.3 - itens do mes (para revisar).txt`.

**Segurança:** `crm_risksignal` (interna: a gestão que vê o criador lê; quem edita marca; o criador nunca lê). Migração `web/0011_rls_sinais_de_risco.py`.

**Como testar:** `tests/test_itens_do_mes.py` (9 testes). Dois testes antigos usavam 28/09 (última semana do mês) e foram atualizados para o "Quase lá" (`test_fila.py`, `test_fila_do_dia.py`).

**Conferência (19/11):** 286 testes passando e 1 pulado (o mesmo de antes). Não aberto no navegador; as telas (ficha com o quadro de sinais e o painel com a lista) foram conferidas pelos testes.

**Decisões pequenas do 4.3:**

| Decisão | Motivo |
| --- | --- |
| "Batalhas em queda forte" = menos da metade da média das 3 semanas anteriores, quando a média é 3 ou mais | O Playbook não define o número; com poucas batalhas, qualquer variação pareceria queda |
| "Horas ou dias abaixo do normal" usa o mesmo corte do diagnóstico de queda (70% das horas ou 2 dias válidos a menos) | Regras v2 do Acompanhamento Semanal |
| Quem é Diamante = Tier do mês fechado no grupo Diamante | Mesma regra do 1:1 mensal |
| O resumo do mês não entra para quem não fez LIVE no mês nem para quem está nos 14 dias | Esses criadores já têm roteiro próprio (régua e onboarding) |
| O aviso às sócias sai pela rotina das 6h, não na hora em que a gestora marca o sinal | A conta junta números da leitura diária e sinais da conversa; uma vez por dia basta para "conversa em até 48 horas" |

### Passo 4.5, o que mudou (Campanhas)

Decisões da Mariana de 22/11: **1A** a gestora vê a posição do criador (só a frase de cada um, sem tabela); **2B** as campanhas novas **da plataforma** (as dos criadores) passam pela aprovação das sócias, e as dirigidas pela Agência ficam como estão; **3** "perto de prêmio" = na faixa premiada ou até 3 posições depois dela. Regras em `engage/campaigns.py`.

- **Leitura com posição:** cada linha de "criadores" pode trazer `posicao`, `pontos` e `pontos_para_subir` (instruções novas em Importar dados › Leitura automática). Tabela nova `CampaignPosition`: **só a gestão lê, o criador nunca (nem a dele), só a leitura grava** (`web/migrations/0013`). Guarda a posição do dia de leitura anterior (reenviar no mesmo dia não apaga a queda). Leitura sem a tabela de classificação não apaga as posições de antes.
- **Aprovação das sócias:** campanha nova da plataforma chega "aguardando as sócias" e não aparece no app, na ficha, na sugestão, na fila nem nas listas. **Painel das sócias › Aprovações › Campanhas novas do TikTok:** mecânica, premia até, prêmios, nível recomendado e resumo (o que o Claude propôs), com "Aprovar" e "Não oferecer". Antes disso, a gestora não marca foco; o que as sócias recusam a gestora não volta a oferecer. Campanhas antigas e as da Agência não mudam.
- **Campanhas › Acompanhamento da sua carteira:** três listas (pode se inscrever e não se inscreveu; perto de prêmio; pode perder posição), com a frase "está em 12º, faltam 800 pontos para o 11º (fora da faixa premiada, que vai até o 10º)". Ordem: a campanha que fecha primeiro e o @, nunca a posição.
- **Fila do dia** (só a campanha do momento de cada criador, porque a gestora só oferece essa): `campanha_inscricao` (ROD-CAMP, do dia seguinte à abertura e de novo da metade, enquanto a leitura mostrar "qualifica-se"); `campanha_posicao` (CAMP-POS com a campanha, a posição e os pontos já preenchidos: na metade e na véspera, para quem está perto de prêmio, ou quando caiu de posição perto da faixa, no máximo a cada 3 dias; nunca no último dia; na última semana do mês, prioridade 1, que é o "Quase lá" de campanha); `campanha_fim` (APO-06, "chegou muito perto", até 2 dias depois do fim, para quem terminou até 3 posições depois da faixa premiada). Campanhas de até 3 dias: só abertura e véspera. Textos do Playbook, sem mensagem nova.

**Como testar:** `tests/test_acompanhamento_campanhas.py` (8 testes), mais o isolamento da posição em `tests/test_isolation.py` e os testes do 3.4 atualizados para a aprovação (`tests/test_campanhas.py`).

**Conferência (22/11):** 307 testes, todos passando, 2 pulados (Playwright não instalado; o teste do 1:1 porque era domingo). Um teste antigo proibia a palavra "posição" em todas as telas da gestão (`tests/test_tom.py`); com a decisão 1A, a tela Campanhas da gestão pode mostrar a posição, e "ranking" continua proibido em todas as telas. Migrações aplicadas no banco local. Não aberto no navegador.

**Falta para funcionar no dia a dia:** copiar as instruções novas (Importar dados › Leitura automática) para o Claude da leitura diária. Sem a posição na leitura, só a lista "pode se inscrever" e o item de inscrição funcionam.

**Decisões pequenas do 4.5:**

| Decisão | Motivo |
| --- | --- |
| A aprovação fica na própria campanha (`Campaign.approval`), numa seção do painel, e não em `ApprovalRequest` | A sócia confere os campos da campanha junto com a decisão; o pedido de manter ou encerrar é por criador |
| O acompanhamento na fila é só da campanha do momento | Visão: "o sistema escolhe uma campanha por criador, e a gestora só envia essa"; as listas mostram todas |
| Sem "premia até" conferido, ninguém fica "perto de prêmio" | Não dá para saber a faixa premiada |
| Sem aviso de posição para quem está em 1º | A mensagem CAMP-POS fala em "próxima posição" |
| Quem ganhou não recebe item no fim | A mensagem de parabéns já pede o Pix: entra no passo 4.6 |
| "Duas olhadas por semana" das campanhas com ranking diário ficou de fora | A leitura não diz qual campanha tem ranking diário; a queda de posição cobre o meio do caminho |

### Passo 4.6, o que mudou (Premiações)

Decisões da Mariana de 23/11: **o criador não pede prêmio** ("a gente envia quando ela ganha"; saiu o botão "Solicitar premiação" da visão); **a gestora ou uma sócia registra na ficha** os prêmios e as datas; **1A** sem Pix no app, a gestora manda a PIX-01 com o formulário Google, como hoje; **2A** todo prêmio passa pelas sócias; **3B** prêmio em Pix tem recibo preenchido (texto provisório); **4** a PIX-01 fica como está. Regras em `crm/awards.py`.

- **Ficha › Prêmios:** "Registrar prêmio que o criador ganhou" (campanha da lista ou escrita, o que ganhou, diamantes na LIVE ou Pix, quantidade ou valor, data e observação). O registro vira um pedido "Premiação" no **Painel das sócias › Aprovações** (aviso no sininho das sócias) e uma nota na linha do tempo. A lista mostra cada prêmio com a situação (aguardando as sócias, não aprovada, a entregar, entregue) e, para diamantes aprovados, "Entregue na LIVE de [data]".
- **Gestão › 🏅 Premiações** (`/gestao/premiacoes/`): esperando as sócias, a entregar, entregues e o custo por campanha (Pix em R$, diamantes em quantidade, sem converter em reais). **Só sócias e financeiro:** os dados do Pix (do app, ou "dados no formulário Google"), "Pago" com a data, "Recibo para imprimir" e "Recibo recebido".
- **Recibo do prêmio em Pix** (`/gestao/premiacoes/<id>/recibo/`): mesmo formato do recibo do Indique e ganhe, com "referente à premiação da campanha" e a declaração de prêmio de campanha eventual. **Texto provisório** até a revisão da Mariana.
- **Fila do dia** (tipo `premiacao`, bloco 2): PIX-01 quando o Pix foi aprovado e o criador não tem Pix no app (prêmio e campanha preenchidos); "Entregar prêmio" (tarefa) para diamantes aprovados; PIX-02 até 7 dias depois do pagamento, com o valor e a campanha. Cada um sai com o "Enviei" ou com a entrega.
- **Painel das sócias › Premiações e indicações:** esperando aprovação, a entregar e o custo por campanha desde o mês passado.
- O criador não vê nada disso no app (as "Conquistas e prêmios" do app são da etapa 5).

**Segurança:** `crm_award` (lê a gestão que enxerga o criador, inclusive o financeiro; o criador nunca; registra quem edita o criador; atualiza quem edita e o financeiro; apaga só as sócias; a aprovação é o pedido às sócias, que só elas decidem). Migração `web/0016_rls_premiacoes.py`. **Corrigido na conferência:** o "aguardando as sócias" da fila (itens de encerramento) passou a olhar só os pedidos de manter ou encerrar, senão um prêmio pendente aparecia ali.

**Como testar:** `tests/test_premiacoes.py` (6 testes). **Conferência (23/11):** 324 testes passando e 1 pulado (Playwright não instalado). Migrações aplicadas no banco local. Não aberto no navegador.

**Decisões pequenas do 4.6:**

| Decisão | Motivo |
| --- | --- |
| Com Pix no app, a fila não traz a PIX-01 | A PIX-01 pede os dados pelo formulário; quem já tem o Pix no app não precisa. A PIX-02 vem depois do pagamento do mesmo jeito |
| Diamantes não têm recibo | O prêmio é entregue na LIVE; o recibo da decisão 3B é do Pix |
| A nota "Pix pago" na linha do tempo é gravada pelo sistema, com o nome de quem marcou | O financeiro paga, mas não edita a ficha do criador |
| A campanha pode ser escrita à mão | Campanha antiga ou que não está no app (ex.: campanha interna de outro mês) |

### Passo 4.7, parte 1, o que mudou (Indique e ganhe)

Pedido da Mariana de 22/11, antes do 4.6, com o regulamento de novembro (`HERA\creator-hub\Regulamento - Indique e ganhe hera - Nov.pdf`). Decisões de 22/11: **1A** a indicação vem do "indicado por" da ficha, preenchido no dia da entrada; **2A** o Pix fica no app, visível só para o financeiro e as sócias (parte 2, vale também para o 4.6); **3A** o app gera o recibo preenchido, o criador assina fora e o financeiro marca "recibo recebido" (parte 2); **4 ok** nas interpretações: horas **e** dias da faixa; "indicada ativa" = ainda na Hera; graduação = a mesma regra do app; meses que fecharam antes da saída continuam devidos; as tabelas aparecem no app como "regra do programa". Regras em `crm/referrals.py`.

- **Registro:** preencher ou trocar o "indicado por" na ficha cria a indicação (`Referral`), "em andamento". Registrada mais de 14 dias (janela do onboarding) depois da entrada fica marcada "registrada depois da entrada". O app marca sozinho como **não validada**, com o motivo, quem já fez parte da Hera (tem saída registrada antes) e quem é de grupo parceiro. Depois de um bônus pago, o "indicado por" não pode mais ser trocado.
- **Gestão › 🎁 Indicações** (`/gestao/indicacoes/`): para validar (as sócias marcam válida ou não validada; o motivo é obrigatório e quem indicou vê), as já decididas e, **só para as sócias e o financeiro**, os bônus a pagar do mês que fechou, por quem indicou, com o total e o dia 20. A gestora vê a situação das indicações da carteira, nunca valores. **Painel das sócias › Premiações e indicações:** para validar, válidas e o total do mês.
- **Cálculo** (rotina diária, `compute`, meses fechados, nunca mexe em bônus pago): Mês 1 = mês da entrada (depois do dia 15, o seguinte); a maior faixa (horas e dias válidos), com 10 mil diamantes no Mês 2 e 25 mil no Mês 3; quem indicou precisa de 25h e 8 dias válidos naquele mês; saída de qualquer um dos dois antes do fim do mês zera aquele mês e os seguintes; graduação = bônus único de R$ 50. Os motivos de "sem bônus" nunca citam números da pessoa indicada.
- **App do criador › Indique e ganhe** (`/indique-e-ganhe/`, botão no fim do Meu progresso; só criadores da Hera): meu link (só link do tiktok.com, com "Copiar"), quanto já ganhei (a receber e já recebido), minhas indicações (o @, a situação e o bônus de cada mês, sem os números da pessoa indicada) e as regras do programa, em linguagem neutra.
- **Configurações:** "Faixas do Indique e ganhe" (13 faixas do regulamento) e, em Configurações da agência, as horas e os dias de quem indicou, o dia de corte da entrada, os diamantes dos Meses 2 e 3 e o bônus de graduação.

**Segurança:** `crm_referral` (lê a gestão que vê qualquer um dos dois e o próprio criador que indicou; a pessoa indicada não lê; só o sistema e as sócias gravam) e `crm_referralbonus` (lê quem indicou, só os dele, as sócias e o financeiro; a gestora não). Migração `web/0014_rls_indique_e_ganhe.py`. O "indicado por" já preenchido virou indicação "em andamento" (`crm/0015`).

**Como testar:** `tests/test_indique_e_ganhe.py` (8 testes). **Conferência (22/11):** 315 testes passando e 2 pulados (os mesmos). Migrações aplicadas no banco local. Não aberto no navegador.

### Passo 4.7, parte 2, o que mudou (Pix, pagamento e recibo)

Aprovada em 22/11 (decisões 2A e 3A).

- **App do criador › Indique e ganhe › Meus dados para o Pix:** nome completo, CPF (conferido pelos dígitos), tipo de chave (CPF, e-mail, celular ou aleatória) e a chave. Depois de guardados aparecem parcialmente escondidos ("***.982.***-25"). Tabela `PixInfo`, feita para servir também às premiações (passo 4.6): **só o próprio criador grava; leem ele, as sócias e o financeiro**; a gestora não (RLS em `web/migrations/0015_rls_pix.py`). Apagados na anonimização (LGPD), junto com o link de indicação.
- **Gestão › Indicações › Bônus a pagar** (sócias e financeiro): o Pix completo de cada pessoa ("sem Pix cadastrado" quando falta), **"Pago"** com a data (avisa quem indicou no sininho: "Bônus do Indique e ganhe pago 💜"), **"Recibo recebido"** com a data (só depois do pagamento) e o link **"Recibo para imprimir"**; atalho para meses antigos com bônus ainda sem pagamento.
- **Recibo** (`/gestao/indicacoes/recibo/<criador>/<AAAA-MM>/`, só sócias e financeiro): o modelo "Recibo — Indique e Ganhe Hera" preenchido (nome, CPF, @, razão social e CNPJ, total, data do Pix, mês e a tabela de indicadas com Mês 1, 2, 3 ou Graduação), pronto para imprimir ou salvar em PDF. O arquivo assinado fica no drive do financeiro; o app só marca "recibo recebido" (o mesmo jeito do print do 1:1).
- **Configurações da agência:** razão social e CNPJ para o recibo (o CNPJ começa vazio: preencher).

**Como testar:** `tests/test_indique_e_ganhe.py` (11 testes: CPF, cadastro do Pix, pagamento, recibo, aviso e isolamento do Pix no banco).

**Decisões pequenas do 4.7 (parte 2):**

| Decisão | Motivo |
| --- | --- |
| "Pago" e "recibo recebido" valem para o mês inteiro de quem indicou | O recibo do modelo é um por mês, com todas as indicadas |
| Dá para marcar "Pago" sem Pix cadastrado (com aviso) | O financeiro pode ter pago por outro caminho; o aviso mostra que falta o cadastro |
| No recibo, "Assinatura da indicadora" virou "Assinatura" | Linguagem neutra; o resto do texto é o do modelo da Hera, palavra por palavra |
| O CPF não é criptografado à parte | O banco já é fechado ao público e o RLS limita a leitura; criptografia extra entra se a revisão jurídica pedir |

**Decisões pequenas do 4.7 (parte 1):**

| Decisão | Motivo |
| --- | --- |
| "Registrada depois da entrada" = mais de 14 dias depois da data de entrada | A ficha só existe depois da leitura do Backstage; dentro dos 14 dias do onboarding ainda é "no dia da entrada" na prática. As sócias decidem |
| A gestora não vê os valores do bônus | O pagamento é das sócias e do financeiro; a gestora acompanha a situação |
| Bônus calculado também com a indicação "em andamento"; só conta "a receber" depois de validada | Quem indicou vê "R$ X quando a indicação for validada" |
| Graduação: o mês da graduação precisa ter fechado antes da saída | Mesma regra dos meses |

### Resumo do mês no app (pedido da Mariana de 19/11, entre os passos 4.3 e 4.4)

Decisões da Mariana de 19/11: o cartão fica no topo do Meu progresso **do dia 1 ao dia 10** e depois em "Meses desde a entrada"; as **dicas saem de um banco com regras** (provisório até a revisão dela); a **gestora pode escrever a própria dica** na ficha, que entra no lugar da primeira automática. Regras em `web/month_summary.py`.

- **Cartão "Seu mês de outubro 🎉"** (`templates/streamer/_month_summary.html`): a mudança de nível ("Você subiu do Nível 5 para o Nível 7 e segue no grupo Diamante 💎🚀"; mesmo nível ou abaixo: "Você fechou outubro no Nível 3, no grupo Prata 💜"; primeiro mês: "Seu primeiro mês fechado com a Hera"); **Onde você se superou** (até 3 números que mais melhoraram contra o mês anterior: diamantes em %, seguidores novos, fã-clube, batalhas, dias válidos, horas; sem melhora, vira "O seu mês" com o que ele fez); **Ideias para novembro, use o que fizer sentido para você** (2 dicas); "Conta com a Hera para o que precisar 🙌".
- **Tela de cada mês:** `/meu-mes/<ano>/<mês>/`, aberta pelo mês em "Meses desde a entrada".
- **Ficha › Visão › "Resumo do mês no app":** o que o criador vê e o campo "Dica da Hera para este criador" (passa pelo verificador de tom; em branco, apaga). Tabela `engage_monthtip` (o criador lê a dele; só quem edita o criador grava; `web/migrations/0012`).
- **Aviso no sininho** nos dias 2 e 3: "Seu resumo de outubro chegou 🎉" (um por mês; começa no dia 2 porque o último dia do mês chega com a leitura do dia 1).
- **Banco de 13 dicas** com a regra de cada uma, para revisão: `HERA\creator-hub\Dicas do resumo do mes no app (para revisar).txt`.
- **Ainda não entram:** "pessoas que mandaram presentes" e vídeos (só na leitura detalhada por criador, que ainda não existe).

**Como testar:** `tests/test_resumo_do_mes.py` (9 testes). No computador da Hera, entre como `streamer01@hera.demo` e toque em "ago/26" em "Meses desde a entrada".

**Conferência (19/11):** todos os testes passando e 1 pulado (o mesmo de antes). O cartão foi aberto no Chrome como streamer01; a demonstração só tinha dados para uma dica, e por isso entrou a 13ª dica (reserva), para todo criador ter 2.

### ⚠️ Logins de demonstração não podem existir em produção

Estes logins têm senha conhecida (`hera-demo-2026`) e servem só para demonstração no computador da Hera:

- `admin@semana.demo` e `gestora.a@semana.demo` até `gestora.e@semana.demo` (criados por `demo_semana`);
- todos os `@hera.demo`, como `admin@hera.demo`, `gestora1@hera.demo` e `streamer01@hera.demo` (criados por `seed_demo`).

Três proteções: os dois comandos se recusam a rodar em produção; o app não liga em produção se encontrar um desses e-mails no banco (erro `hera.E002` no log); e a regra está no guia de publicação. **Produção usa um banco novo. Nunca copie o banco de demonstração para produção.**

### Decisões pendentes da Mariana

- [x] **Nome da página educacional (passo 3.2):** **Hera Academy** (decisão de 18/11).
- [x] **Tela inicial (passo 3.1):** Avisos, Benefícios, Pesquisa e a dica do dia ficam no fim da tela: **manter** (decisão de 18/11).
- [x] **Frase de quem já passou da marca do próximo nível (passo 3.1):** trocada em 18/11 por uma forma neutra que avisa a troca de grupo: "Seus diamantes deste mês já estão na faixa do grupo Ouro. A troca de grupo acontece no fechamento do mês." Quando o grupo não muda (ex.: T2 → T3, os dois Prata) ou no Primeiro Mês: "Seus diamantes deste mês já estão na faixa do Nível 3. A mudança acontece no fechamento do mês." (`web/progress.py:reached_phrase`, testes em `tests/test_meu_progresso.py`).
- [x] **Decisões 1 a 4 das mensagens** (revisão da Mariana de 18/11, arquivo `HERA\creator-hub\Mensagens - decisoes 1 a 5 (para revisar).txt`), aplicadas pela migração `engage/0019_revisao_mensagens_18_11.py`, que troca só as mensagens revisadas e guarda o texto anterior como versão:
  1. SAI-01 sem o final "sem prazo de espera nenhum"; RES-01 "me conta quando aconteceu (o dia e a hora)"; BAT-PEDIDO "a hora" e "⏰ Hora:"; BAT-ATUALIZA "a batalha passou para as 20h". A biblioteca padrão não tem mais palavra vetada.
  2. REG-14, QUEDA-01, REC-01 e CONVITE-APP com o texto da Hera (origem "Criado pela agência"; nenhuma provisória). Em QUEDA-01, o trecho que a gestora completa ficou entre colchetes, como nas outras mensagens, e em forma neutra.
  3. Cadência depois do D15 com a versão para quem já é da casa: NR-24H-CASA, NR-2D-CASA e NR-3D-CASA (a fila escolhe sozinha pela fase; o +5 dias é o mesmo para todos).
  4. Mural de batalhas continua sem o bloco de destaques.
- [x] **Decisão 5 (dúvidas frequentes do roteiro), 18/11:** entram **nas duas**. Na biblioteca de mensagens já entraram 23 respostas (códigos DUV-*, etapa "Dúvidas frequentes", migração `engage/0020`), com os textos revisados; a graduação saiu e "O que é uma batalha oficial?" é a própria BAT-PEDIDO. O quadro de graduação do Meu progresso **fica** para os testes iniciais.
- [ ] **Recibo do prêmio em Pix (passo 4.6):** texto provisório na página do recibo (`templates/gestao/award_receipt.html`): "referente à premiação da campanha" e "Declaro que esse valor é um prêmio de campanha, eventual e ligado ao resultado da campanha, e que não constitui salário nem gera vínculo de emprego com a Hera". Revisar (e, se quiser, passar pela revisão jurídica). Preencher o CNPJ em Configurações da agência.
- [ ] **Mensagem 1A1-MARCADO (1:1 marcado pelo app, 02/12/2026):** texto provisório na biblioteca (menu Mensagens).
- [ ] **Dicas do resumo do mês no app:** 13 dicas com regra, em `HERA\creator-hub\Dicas do resumo do mes no app (para revisar).txt`, com 3 perguntas.
- [ ] **Mensagens do passo 4.3 (itens do mês):** 6 textos provisórios em `HERA\creator-hub\Mensagens do passo 4.3 - itens do mes (para revisar).txt`, com 2 perguntas (textos e o número de diamantes no "Quase lá").
- [ ] **Roteiro do teste do app (passo 3.7):** `HERA\creator-hub\Roteiro do teste do app - passo 3.7 (para revisar).txt`, com 4 perguntas.
- [ ] **Central de dúvidas (passo 3.5):** as respostas do roteiro entraram adaptadas para o criador, junto com a revisão "Tier → Nível". Falta a Mariana revisar `HERA\creator-hub\Central de duvidas - revisao do passo 3.5 (para revisar).txt` (substitui o arquivo antigo de 11/11), com 4 pontos de atenção.
- [ ] **Cobertura e quem cobre (passo 2.7) e a aprovação da etapa 2:** a Mariana decide depois do teste da gestão (18/11).
- [ ] **Cobertura (passo 2.7):** quem cobre enxerga a carteira inteira da gestora ausente, só naquele dia, e só registra contato. Confirmar se está bom assim, ou se o acesso deve ficar restrito aos criadores com item que não pode esperar.
- [ ] **Quem cobre cada gestora:** escolher na tela Carteiras (uma sócia, a Fernanda ou a Adrielly). Enquanto não escolher, cobrem as sócias.
- [x] Textos do Playbook com palavra vetada, 4 provisórias, cadência depois do D15 e mural de batalhas: decididos em 18/11 (ver "Decisões 1 a 4 das mensagens", acima).
- [x] Meta individual, missão da semana e disparo assistido: **remover** (feito em 14/11).
- [x] Login: **trocar pelo fluxo da visão** (feito em 14/11).
- [x] Painel das sócias: **pode mostrar bônus, receita e moedas**, só para Mariana e Aline (regra atualizada no `CLAUDE.md`; o painel é da etapa 4).
- [ ] Itens "Em aberto" da própria visão (regulamento do Indique e ganhe, nome da página educacional, revisão jurídica, criadores do teste, opinião da Anna sobre a fila).

### Resultado do mapeamento de 14/11 (resumo)

- **Já atende:** importação diária com plano B, regra dos 14 dias, dois relógios do onboarding, carteiras com histórico, isolamento de dados, link do grupo na ficha, sem ranking, verificador de tom nas telas, 1:1 com 7 blocos, cadência de não-resposta, aulas assistidas na ficha, central de dúvidas.
- **Precisa mudar:** tela inicial (vira Meu progresso), "Tier" (vira Meu nível) e grupos antigos, textos que sugerem número ou horário ("Acelerar", "precisa/dia", missões), Academy (abre por nível, sem "obrigatória"), campanhas (uma por criador), fila de ação (vira fila do dia), ficha, onboarding, 1:1 (canal, print, anotações), mensagens com palavras vetadas, saída (motivo em lista e aprovação das sócias), relatórios (viram painel das sócias), recrutadora até o D15.
- **Falta:** motor de fases, trilha e nicho, estado da semana, itens fixos da rotina diária, Meu plano, simulador, marco da 1ª LIVE, conquistas, Indique e ganhe, premiações e Pix, push, aniversário, aprovações e sorteio das sócias, campanhas por criador e as 3 listas.
- **Existe e a visão não prevê:** benefícios e cupons, pesquisas e NPS, disparo assistido, tags internas, meta individual, missão e dica do dia, `Outbox`, campanhas de pontos e relâmpago, perfil de comunidade, login pelo Google, anonimização automática em 180 dias.

## Histórico: passos 1 a 3 da visão de 11/11

| Passo | Situação |
| --- | --- |
| 1. Preparação (unificar as duas cópias, regras no `CLAUDE.md`) | ✅ 11/11 |
| 2. Regras nas telas que já existem (sem ranking, palavras vetadas, linguagem neutra) | ✅ 11/11, aguardando aprovação |
| 3. Importação diária (pela gestão ou pelas sócias) | ✅ 11/11, aguardando aprovação |
| 4 a 8 | Refeitos como passos 2.2 a 2.6 do plano atual |

**Passo 2, o que mudou:** não existe mais ranking em nenhuma tela (as colunas de posição saíram do banco; a campanha interna na gestão lista participantes em ordem alfabética, com valor e "chegou ao alvo"). Nas telas do criador saíram meta, relatório, cobrança, prazo e horário, e a linguagem ficou neutra ("Falar com a Hera", "Valeu!"). A central de dúvidas e as dicas foram reescritas, inclusive as já gravadas no banco (migração `engage/0005`).

**Como testar:** `python manage.py test tests` (63 testes). O teste `tests/test_tom.py` abre as telas do criador e falha se aparecer palavra vetada ou ranking. O verificador fica em `engage/tom.py`.

**Decisões pequenas do passo 2:**

| Decisão | Motivo |
| --- | --- |
| "Sua gestora" virou "a Hera" (botão "Falar com a Hera", "Seu contato na Hera") | Linguagem neutra sem inventar termo novo |
| "X% da meta" virou "X% do caminho"; "meta batida" virou "você chegou lá" | Tira a palavra sem mudar o cálculo |
| Categoria "Metas" da central de dúvidas virou "Regras da plataforma" | Regras do TikTok aparecem como regras da plataforma |
| O verificador também barra ranking, gestora, obrigada/o, juntas/os e bem-vinda/o | Cobre a linguagem neutra, além das cinco palavras da regra |
| As palavras-chave de busca da central de dúvidas continuam com "meta" e "horario" | Não aparecem na tela e ajudam quem busca por essas palavras |

**Pedir batalha (ajustes de 11/11, pedidos pela Mariana):** um tipo só ("Batalha agendada"); o criador pode oferecer até 3 outras opções de dia e hora; escolhe 1 ou 3 rounds; não escolhe oponente, não informa duração e não pede divulgação. A Hera busca alguém do mesmo nível e avisa no grupo e no app. Um botão no topo abre a aula marcada como "explica a batalha oficial" (cadastro da aula). No perfil saiu "Aceito convites de batalha".

**Passo 3, o que mudou:** a importação do Backstage ("Dados do criador") passa a ser diária e pode ser feita pela gestora ou pelas sócias (Admin); a planilha "Task" do fechamento continua com Admin e Financeiro. O painel avisa quando a importação de hoje ainda não foi feita, com o botão "Importar agora", e marca "atrasada" depois de 2 dias (configurável). As telas "semana a semana" somam os dias por semana (segunda a domingo). A missão "sem LIVE" passou a contar dias. Os textos do criador dizem que os números atualizam todo dia.

**Como testar o passo 3:** entre como `gestora1@hera.demo`, abra "Importar dados" e envie um arquivo "Dados do criador". Antes de gravar, o painel mostra o aviso; depois, mostra "Backstage importado hoje às HH:MM".

**Decisões pequenas do passo 3:**

| Decisão | Motivo |
| --- | --- |
| A pré-visualização da importação lê o banco como "sistema" (como a gravação já fazia) | O arquivo traz a agência inteira e a gestora só enxerga a própria carteira; sem isso, criadores de outra carteira apareceriam como "novos" |
| "Importação de hoje" = lote gravado hoje, no dia de São Paulo | É o que a pessoa que importa enxerga no relógio dela |
| Alerta de atraso passou de 8 para 2 dias sem importar | 8 dias era da importação semanal; 2 dias tolera um dia sem importar |
| ~~O número individual de diamantes continua sendo definido pela gestão~~ | Decisão de 11/11, **revogada em 14/11**: a meta individual foi removida |

**Pendências conhecidas:** as 42 mensagens do Playbook ainda têm palavras vetadas (passo 8); a tela "Meu Tier" e uma resposta da central ainda citam os grupos antigos (passo 5); os dados de demonstração terminam em setembro, então telas do mês corrente aparecem vazias até a primeira importação real.

## 1. O que foi implementado e o que falta

### MVP

| Função | Status | Observação |
| --- | --- | --- |
| Login com e-mail e senha, sessão de 90 dias | ✅ | Trocado em 14/11: saíram o código por e-mail e o Google |
| Primeiro acesso com código gerado pela gestão (@ + código + e-mail + senha) e termo LGPD | ✅ | Trocado em 14/11: saiu o convite por e-mail |
| Papéis (Admin, Gestora, Recrutadora, Conteúdo, Financeiro, Analista) e escopo por carteira | ✅ | Aplicado em 2 camadas: Django e RLS no Postgres |
| Banco multi-agência (`agency_id`) e grupos parceiros | ✅ | Acesso de streamer liberado por grupo parceiro |
| Importação: templates PT/EN, mapeamento, validação, pré-visualização, snapshot, desfazer | ✅ | Reconhece saídas ("O criador deixou a agência") pelo @ |
| Motor: referência do TikTok derivada, ritmo, previsão, Tier (mês fechado), grupo, Primeiro Mês | ✅ | Meta individual removida em 14/11 |
| Tela do streamer: Meu mês, contagem dos 14 dias, Tier, campanhas, dica, Academy, data dos dados | ✅ | Missão da semana removida em 14/11 |
| Desempenho (meses, semana a semana, melhor mês) | ✅ | |
| Dashboard com fila de ação (sem LIVE, queda > 30% com árvore de decisão, perto do Tier/graduação, onboarding em risco, cadência, 1:1 e planos vencidos, pedidos) | ✅ | Itens podem ser dispensados por 7 dias |
| CRM: tags, notas, 1:1 com 7 blocos, plano de ação, contatos, saída, histórico de @ e carteira | ✅ | |
| Onboarding D1–D15 com dois relógios e marcação automática | ✅ | |
| Mensagens do Playbook (42 modelos) com variáveis: copiar, abrir o grupo e "Enviei" | ✅ | Só o "Enviei" registra o contato (14/11) |
| Cadência de não-resposta (+24h, +2d, +3d, +5d) | ✅ | |
| ~~Disparo assistido por público (F2)~~ | Removido | Decisão de 14/11 |
| Avisos com público por grupo/Tier/parceira + notificações no app | ✅ | |
| Campanhas oficiais: só os destaques do mês, com resumo do que fazer, prêmios, botão para o TikTok e "Chamar minha gestora" | ✅ | Ajuste de 29/09 |
| Botão "Chamar minha gestora" ligado ao grupo individual do WhatsApp (link cadastrado por creator) | ✅ | Ajuste de 29/09 |
| Campanhas (destaques TikTok e da Hera): card com resumo e prêmios que abre direto no TikTok, sem ranking no app; acompanhamento interno só no painel | ✅ | |
| Academy com vídeos por link e progresso | ✅ | |
| Central de dúvidas: busca no Q&A (sem IA), sinônimos, respostas com os números do streamer, "perguntar para minha gestora" (F1) | ✅ | 23 perguntas iniciais do Manual e Playbook |
| Benefícios e cupons com cliques e "usei o cupom" (F4) | ✅ | |
| Pesquisas com uma pergunta por tela, NPS, anônimas (F5) | ✅ | |
| Pedido de batalha (oficial, especial, PK, cohost) com aviso das 21h (F6) | ✅ | Atalho na tela inicial |
| Atalhos na tela inicial: Tirar dúvida, Pedir batalha, Benefícios; botão "Ajuda" no topo | ✅ | Ajuste de 29/09 |
| Relatório mensal básico, CSV, métricas de sucesso | ✅ | |
| Rotina diária: avisos agendados, fim do aviso prévio, anonimização LGPD, alerta de importação atrasada | ✅ | Agendar no Railway |
| Log de ações administrativas | ✅ | Configurações → Audit logs |
| PWA instalável, funciona offline com página de aviso | ✅ | Ícone provisório; trocar pelo logo oficial |

### Ainda não feito (fora do MVP)

- **V2:** conquistas, badges e sequências de dias; Comunidade (F3); campanhas de pontos (tabela já existe); API oficial do WhatsApp (tabela `Outbox` já existe); acesso para gestores de parceiras (papel e regra no banco já existem); push; Google Sheets; fechamento por parceira; pareamento de batalhas; orçamento de prêmios; quiz pós-treino.
- **V3:** IA (resumo semanal, coach, risco), réguas automáticas, módulo de recrutadoras, venda para outras agências.
- **Faltou no MVP:** telas próprias de cadastro para Campanhas, Academy e Conteúdos. Hoje elas usam o painel de cadastros do Django: funciona, mas é menos bonito.

## 2. Decisões pequenas tomadas durante a construção

| Decisão | Motivo |
| --- | --- |
| "Meta em risco" = chegar ao Dia 10 sem 5 dias válidos e 15h | Regra do Playbook, simples de explicar |
| CSS próprio em vez de Tailwind | Nenhuma etapa de build: mais fácil de manter |
| Telas de cadastro de conteúdo no painel do Django | Economiza semanas; troca por telas próprias na V2 |
| ~~Senha opcional além do código por e-mail~~ | Trocado em 14/11: todos entram com e-mail e senha; o código por e-mail saiu |
| Recálculo roda como "sistema" logo após cada importação | Rankings e grupos precisam comparar creators |
| Ranking mostra só @ (público no TikTok), Tier e valor | Nada de dado pessoal para outros streamers |
| Notificações para outras pessoas criadas como "sistema" | O remetente não pode ler a notificação alheia (RLS) |
| Meta de diamantes sem meta do TikTok = mínimo do próximo Tier | Sempre existe uma meta a mostrar |
| Recrutadora vê os creators que recrutou, mas não edita | Segue a matriz de permissões aprovada |
| Campanha que não fecha com a data da importação (ex.: fim de semana) usa a importação mais próxima | Limite da importação semanal |
| Removido o `railway.json`; o comando de início e a rotina diária são configurados no painel do Railway (guia de publicação, passos 7 e 10) | O Railway descontinuou esse arquivo e o construtor NIXPACKS; além disso, o arquivo sobrescreveria o comando do serviço da rotina diária |
| O app só liga se passar na trava `hera.E001` (`check --deploy --database default`) | Antes, a verificação só rodava se alguém lembrasse de chamá-la, e sem `--database` ela nem era executada |
| Em produção, o app não liga sem `SECRET_KEY` | Evita publicar com a chave de desenvolvimento |
| `healthcheck.railway.app` sempre permitido em `ALLOWED_HOSTS` | Sem isso, a verificação de saúde do Railway falha e o deploy não completa |
| Banners de campanha não devem ser enviados até existir armazenamento de arquivos (R2) | O disco do Railway é apagado a cada nova versão |
| Logo do grupo parceiro guardado no banco (PNG reduzido para caber em 600 x 240 px, até 2 MB no envio), não em arquivo (03/12/2026) | O disco do Railway é apagado a cada nova versão; o logo é pequeno e não pede armazenamento externo |
| Paleta da marca do grupo com 9 cores, todas com contraste de 4,5:1 ou mais com texto branco (teste em `tests/test_gestora_parceira.py`) | Cor livre pode deixar os botões ilegíveis |
| A cor do grupo troca só a cor principal (`--purple`) e o botão secundário; o dourado de "melhor mês", dos números e do nível continua | Mantém a leitura dos números igual para todos e a identidade da Hera |

## 3. Custos mensais estimados (hospedagem)

Preços do Railway por uso: memória ≈ US$ 10 por GB/mês, CPU ≈ US$ 20 por vCPU/mês, disco ≈ US$ 0,16 por GB/mês, plano Hobby com mínimo de US$ 5 ([railway.com/pricing](https://railway.com/pricing)). Câmbio de R$ 5,16. São estimativas: o consumo real aparece no painel do Railway depois do primeiro mês.

| Creators | App (web) | Banco | Rotinas / e-mail | Total estimado |
| --- | --- | --- | --- | --- |
| 150 | 0,35 GB, pouca CPU ≈ US$ 4–5 | 0,25 GB ≈ US$ 3 | e-mail grátis (Resend até 3 mil/mês) | **US$ 7–10 ≈ R$ 36–52** |
| 1.000 | 0,7 GB ≈ US$ 10 | 0,5 GB ≈ US$ 7 | e-mail grátis ou US$ 20 | **US$ 18–40 ≈ R$ 93–206** |
| 5.000 | 2 instâncias, 1,6 GB ≈ US$ 26 | 2 GB + 15 GB disco ≈ US$ 32 | worker de recálculo ≈ US$ 9 + e-mail US$ 20 | **US$ 80–100 ≈ R$ 413–516** |

Fora da hospedagem: domínio (≈ R$ 40/ano). A API oficial do WhatsApp, se ligada na V2, soma ≈ R$ 40–235/mês com 150 streamers.

## 4. Riscos e próximos passos recomendados

### Riscos

1. **Usuário do banco errado.** Se o app conectar como superusuário, as regras de segurança do banco deixam de valer. Mitigação: comando `criar_usuario_banco` e verificação automática `hera.E001`.
2. **Importação esquecida.** Com importação semanal, uma segunda sem importar deixa a tela do streamer com números velhos. Mitigação: data sempre visível e alerta para o Admin após 8 dias.
3. **Mudança no formato do Backstage.** O TikTok pode renomear colunas. Mitigação: mapeamento pela tela, salvo como modelo.
4. **Recálculo lento com muitos creators.** Hoje leva cerca de 30 ms por creator (5.000 creators ≈ 2–3 minutos por importação). Antes de passar de 1.000, mover o recálculo para uma fila em segundo plano.
5. **Conteúdo desatualizado no Q&A.** A central de dúvidas só é boa se as respostas forem mantidas. Mitigação: lista de buscas sem resposta e "não ajudou" na tela de Conteúdos.
6. **Regras divergentes nos documentos.** O Manual ainda fala em 4 meses de carência; o app usa 90 dias. Atualizar o Manual.
7. **Dados sensíveis.** WhatsApp e e-mail ficam numa tabela separada e são anonimizados depois da saída. Revisar o termo LGPD com um advogado antes de abrir para todos.

### Próximos passos

1. Publicar no Railway e criar o Admin (1 dia). **Em andamento (30/09):** configuração e guia (`docs/COMO_RODAR_E_PUBLICAR.md`, parte B) prontos. Falta: instalar Python e GitHub Desktop neste computador, rodar os testes e seguir os passos 1 a 10 do guia. Como testar: o deploy fica verde no Railway, `/accounts/login/` abre e o Admin entra com e-mail e senha.
2. Trocar o ícone pelo logo oficial e revisar os textos das 42 mensagens e das 23 perguntas do Q&A.
3. Importar os meses reais (julho a setembro) e conferir 5 creators contra o Backstage.
4. **Piloto de 2 semanas** com 1 gestora e cerca de 20 streamers diretos. Medir uso semanal, dúvidas sem resposta e tempo da gestora.
5. Liberar para toda a base Hera direta; depois, grupo parceiro por grupo parceiro.
6. ~~Depois de 2 meses de disparo assistido, decidir sobre a API oficial do WhatsApp.~~ Decidido em 11/11 e 14/11: sem API do WhatsApp e sem disparo assistido.
7. Começar a V2 pelas telas próprias de cadastro, pela Comunidade e pelas conquistas.
