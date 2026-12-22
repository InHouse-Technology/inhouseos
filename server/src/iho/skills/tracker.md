---
title: Protocolo do tracker compartilhado
---

# Tracker compartilhado

O tracker de {{company}} é a **única fonte** das ações e decisões de todo mundo. O second
brain não guarda cópia: toda leitura e toda escrita vão direto às ferramentas `tracker_*`
deste servidor, com e sem pasta local. Quem chama é identificado pelo login; toda escrita
fica atribuída a essa pessoa. Sem isso, a ação de uma pessoa fica presa no brain dela e o
agente de mais ninguém enxerga.

## Regras

- **Ação é compartilhada sempre.** Veem quem pediu, quem deve, membros do projeto e a
  liderança. Conteúdo sensível (1:1, RH, remuneração, saúde, vida pessoal) entra com título
  neutro, **mas único**: área, data do pedido e um número (`Pessoas: pendência de 08-10 (2 de 5)`).
  Cinco ações com o mesmo título neutro ninguém distingue, nem a checagem de duplicata. O
  `context` também fica neutro: o detalhe sensível não entra no tracker, nem no context; fica no
  brain da pessoa.
- **Título curto, explicação no `context`.** O título da ação e a pergunta da decisão são uma
  linha só, de até uns 100 caracteres, que dá para agir lendo na lista: o que fazer ou decidir,
  sobre o quê. Sem histórico nem justificativa; título que não cabe numa linha costuma ser mais
  de uma ação. O resto vai no `context` (markdown, sem limite prático): por que o item existe;
  de onde veio (reunião, thread, e-mail), citado com link ou `[[pagina]]`, nunca colado; o que
  já foi tentado ou combinado; e, na decisão, as opções e o que acontece depois de cada uma.
  `source` e `source_ref` continuam sendo o link da origem. O `context` é o porquê e muda pouco;
  o andamento (parte entregue, resposta que chegou) vai em nota.
- **Pronto.** Registre em `done_definition` o resultado que dá para conferir, por exemplo
  “A Vértice recebeu a proposta com o frete separado por região”. É opcional na criação
  comum e no lote de reunião. Não interrompa o registro para perguntar.
<!-- agents -->
  Antes de atribuir a um agente, proponha o pronto e peça confirmação à pessoa antes de
  executar. Só delegue com o pronto confirmado, já salvo ou no mesmo pedido. Vale para
  `personal_agent` e para `waiting_on_email` de agente registrado (`@agents.iho`). Sem pronto,
  o tracker recusa com `done_definition_required`. Em OL antiga sem pronto, combine e grave
  o critério antes de executar.
<!-- /agents -->
- **Plano sugerido.** Ao criar a OL, se a conversa tem contexto, inclua em `suggested_plan`
  3 a 5 passos curtos, cada um com quem faz: `agente` (faz e avisa), `agente_com_ok` (prepara
  e a pessoa aprova) ou `pessoa` (conversa, negociação, decisão), e o `session_id` da sessão
  desta conversa. Sem contexto, crie sem plano: não invente nem pergunte. O plano é sugestão,
  nunca ordem: quem executa parte dele e decide. Quando a OL muda de rumo (reatribuída, escopo
  novo, parte entregue), refaça o plano no `tracker_update_action`.
- **Material de apoio.** Quando a pessoa citar onde está a pasta, arquivo do Drive, artefato,
  canal do Slack ou página do brain, guarde o endereço em `context_links`. Use o endereço
  informado, sem inventar nem abrir o material. O pronto e os links têm a mesma visibilidade
  da OL. Evite detalhes sensíveis e links com credenciais.
- **Item citado leva título.** Em toda resposta, mesmo fora dos rituais, use
  `[OL-NNNN](url) "contexto curto"` ou `[D-NNNN](url) "contexto curto"`. Nunca só o número.
  Resuma o título da ação ou a pergunta da decisão em poucas palavras, entre aspas,
  na língua da conversa. Em listas, cada linha traz o item assim. Vale também no brain/wiki.
  Use o campo `url` da resposta se for um endereço completo (`https://…`). Senão, use
  `<tracker>/ol/<id>` ou `<tracker>/d/<id>`, com o id numérico sem zeros à esquerda.
  Sem a base do tracker, use só o id e o contexto entre aspas. Nunca invente o endereço.
- **Só com pedido explícito e destinatário claro.** Abra pendência quando alguém pediu algo a
  uma pessoa nomeada (ou prometeu a alguém) e a resposta não veio. Não abra: conversa
  resolvida na hora, pedido difuso a um canal, item de plano ou planilha, pendência que você
  deduziu. Nunca ponha alguém como `waiting_on` sem que o pedido tenha sido feito a ele. Na
  dúvida, pergunte.
- **A mesma já existe?** O tracker recusa duplicata provável (erro `conflict`, nada gravado) e
  lista as parecidas. Mostre à pessoa: é o mesmo pedido, use a existente (nota ou update); é
  outro, crie com `allow_duplicate: true` e um título que diferencie. Nunca passe
  `allow_duplicate` sem olhar.
- **Uma pessoa por ação, uma entrega por ação.** "B2C até 01-10 e B2B até 02-10" são duas.
- **Entrega parcial não fecha nem fica parada.** Troque o título para o que falta ou divida, e
  registre a parte entregue: `tracker_record_event(entity_type=action, entity_id=<id>,
  kind=note, payload={"text": "...", "evidence": "<link>"})`.
- **Antes de mexer numa ação, leia o brain.** O `context` e as `notes` da ação, o `wiki/daily/` mais recente
  e o `wiki/weekly/` mais recente do brain da pessoa, e uma busca pelo `OL-NNNN`.
  O título pode estar atrasado em relação ao que já foi entregue.
- **O SLA conta do registro.** Sem prazo, vence pelo SLA da sev desde o último bump ou o dia
  em que entrou no tracker. Não ajuste `asked_at` para fugir do SLA.
- **Espera de terceiro não é vencido.** Quem trava é de fora (fornecedor, cliente,
  plataforma): `waiting_on_email` é a pessoa de {{company}} que acompanha, `waiting_external`
  diz de quem se espera e `review_at` quando reavaliar. **Nunca registre bump falso** para
  zerar o relógio. A bola voltou para alguém de dentro: `waiting_external: null`.
- **Prazo combinado vai em `due_at`**, não no título nem na sev.
- **Reatribuir é update, nunca fechar e recriar**: `tracker_update_action` /
  `tracker_update_decision`. O id fica, e o `OL-NNNN` citado na wiki continua valendo.
- **E-mail, não handle.** O tracker identifica por e-mail. Resolva `@handle` pelo perfil do
  chat. Nunca invente: sem saber quem é, anote no `wiki/daily/` com "quem deve: ?" e pergunte.
- **Projeto pelo slug**, conferido em `tracker_list_projects`. Sem projeto claro, sem projeto.
- **Fechar exige evidência**: link ou citação da resposta. Sumir do acompanhamento não fecha.
- **Fechar e decidir dizem o que se fecha.** Todo `tracker_close_action` leva
  `expect_title_contains` e todo `tracker_decide` leva `expect_question_contains`, com um
  termo distintivo do item. Id errado com expect é erro sem gravar nada; sem expect, fecha o
  item errado em silêncio. Se o expect falhar, releia, ache o id certo e chame de novo.

## Campos da ação (`tracker_create_action`)

| Campo | O que é |
|---|---|
| `title` | uma linha curta (até uns 100 caracteres): o que fazer, sobre o quê |
| `context` | opcional, markdown: por quê, de onde veio (com link), o que já foi tentado, o que já se sabe. Nada sensível. Teto de 50.000 caracteres, só contra abuso |
| `done_definition` | o que precisa ser verdade para concluir a OL (teto de 5.000 caracteres) |
| `context_links` | itens com `url` não vazia (até 2.048 caracteres) e `label` opcional (até 100); teto de 100 links |
| `suggested_plan` | `steps` de uma linha cada (`text` até 1.000 caracteres; teto de 30 passos) e `who` (`agente`, `agente_com_ok` ou `pessoa`); `session_id` opcional. O servidor grava quem fez e quando |
| `waiting_on_email` | quem deve, uma pessoa |
| `requester_email` | quem pediu |
| `type` | `loop` (a pessoa pediu) ou `commitment` (a pessoa prometeu) |
| `sev` | 1 bloqueia produção · 2 bloqueia alguém · 3 pode esperar |
| `source`, `source_ref` | `chat:#canal`, `dm:@x`, `email`, `meet`, `drive`; e o link ou `[[pagina]]` |
| `asked_at` | data do pedido original |
| `due_at` | prazo de entrega combinado |
| `waiting_external`, `review_at` | espera de terceiro, fora do SLA |
| `project` | slug |
| `goal` | meta impactada (como no Compass). Sem ela, a ação de projeto herda a meta primária do projeto (`goal_inherited`); só preencha para trocar, ou na ação fora de projeto que move uma meta. `tracker_list_actions(goal=...)` lista por meta |
<!-- agents -->
| `personal_agent` | referência `<e-mail do dono>/<slug>`; o dono é `waiting_on_email` |
<!-- /agents -->
| `process` | o processo do Playbook a que a ação pertence: o slug da página em `wiki/processes/` (`compras`) e, quando dá para saber, o passo (`compras#2`, o número da lista de Passos). Preencha quando a ação é claramente uma etapa de um processo em uso: abrir a RC, homologar o fornecedor, aprovar o pagamento. Na dúvida, deixe vazio; nunca invente processo (o servidor recusa o que não existe e lista os que existem). `tracker_list_actions(process=...)` lista por processo, por passo ou `none` |

Decisão (`tracker_create_decision`): `question` (uma linha, como o título da ação), `context`
(por que decidir, as opções e o que acontece depois de cada uma), `decider_email`, `deadline`,
`priority` (alta, media, baixa), `visibility` (`project`, `leadership`, `private`). Cite o `D-NNNN` na
página da wiki de onde ela saiu: é por ele que o desfecho volta à página. O registro da
decisão vive aqui, nunca numa página do Playbook. Decidida, se ela muda uma regra que vale
daqui para a frente, a regra vai para o processo ou a política no Playbook pelo `/promover`,
citando o `D-NNNN`; se dá a direção do período, vira sugestão para quem publica o Compass; se é
temporária ou só vale dentro de um projeto, fica só aqui, com `project` (`company.md` →
Decisões e projetos).

Exemplos:

- Ação. `title`: `Enviar à Vértice a proposta revisada com frete por região`. `context`: `Na
  reunião de 12-11 ([[meetings/2026-11-12-vertice]]) a Vértice pediu o frete separado por região
  antes de assinar; a primeira proposta tinha preço único. Comercial já aprovou a tabela nova
  (link da thread). Falta montar e enviar.`
- Decisão. `question`: `Renovamos o contrato do CD Extrema por 12 ou 24 meses?`. `context`: `O
  contrato vence em 31-01 (link do e-mail). 12 meses: reajuste de 8%, e a mudança de CD volta à
  mesa em julho. 24 meses: reajuste de 5%, com multa se sairmos antes. Financeiro prefere 24;
  Operações quer manter a mudança possível.`
- Não: `title`: `Conforme falamos na reunião de ontem com a Vértice, que pediu frete por região
  porque a proposta tinha preço único, revisar e mandar de novo`. O porquê vai no `context`.

## Operações

- **Abrir**: `tracker_create_action`, `tracker_create_decision`.
- **Editar**: `tracker_update_action`, `tracker_update_decision`. Só os campos enviados mudam;
  `null` limpa campo opcional. `context` omitido fica como está; `context: ""` limpa; enviado,
  substitui o anterior inteiro: leia o atual antes e mantenha o que ainda vale. Ação fechada:
  `tracker_reopen_action` antes.
- **Pronto e links** aparecem na lista mesmo sem `include_context`. Em `tracker_update_action`,
  `done_definition` vazio ou nulo limpa o pronto quando permitido. Use
  `add_context_links=[{"url":"https://example.com/pasta","label":"Propostas"}]` para incluir
  ou mudar o rótulo e `remove_context_links=["https://example.com/pasta"]` para remover.
  A URL exata identifica o link. Remoções vêm antes das inclusões.
- **Plano** também aparece na lista e no digest. `suggested_plan` enviado substitui o plano
  inteiro, `null` apaga, e o histórico da OL guarda os passos anteriores.
- **Cobrar**: `tracker_bump_action`, só depois que a pessoa disse que cobrou.
- **Fechar**: `tracker_close_action(action_id, evidence, status, expect_title_contains)`.
  `done`; `wontfix` com `reason`; `moved` (virou issue ou outra coisa); `duplicate` com
  `duplicate_of`; `not_mine` (só quem deve, quando não reconhece; volta para quem pediu).
- **Quem fez o `done`** (`executor`): mande sempre no `done`. `assisted` quando você produziu
  o entregável nesta conversa (o e-mail que saiu, a issue, o doc), mesmo que a pessoa tenha
  apertado enviar; `human` quando ela fez e você só achou ou registrou a evidência, como no
  pacote e no sweep. Na dúvida, `human`.<!-- agents --> `agent` é do agente pessoal e o servidor grava
  sozinho: não mande.<!-- /agents -->
- **Desistida** (`wontfix`): para a pessoa, diga sempre **Desistida**, com o motivo ao lado.
  `reason` é obrigatório:
  - `desistencia`: a pessoa não vai fazer. Evidência opcional. Conta entre os itens desistidos.
  - `perdeu_sentido`: o contexto mudou ou foi resolvido de outro jeito. Exige evidência (uma
    linha ou link), como o `done`. Não conta como desistida: por isso, sem evidência, é `desistencia`.
  - `expirada`: só o sistema marca (abaixo). Não use.
  `wontfix` antigo, sem motivo, não conta como desistida.
- **Expiração**: ação aberta sem nenhum movimento há 45 dias fecha sozinha como Desistida
  (`expirada`), com o evento `expired`. Movimento é bump, nota, edição (título, sev, projeto,
  prazo), reatribuição e reabertura; cobrança registrada (`follow_up_sent`) não conta. Nunca expira:
  ação com `due_at` no futuro e espera de terceiro com `review_at` no futuro. Cada ação traz
  `expires_in` (dias até expirar; `null` quando isenta); o digest traz `expiring_soon`, as que
  a pessoa deve e expiram em até 15 dias. Diga "expira em N dias" e ofereça as três saídas:
  fechar com evidência (já foi), prazo novo (ainda vale) ou Desistida (desisto). Antes do
  aviso, o digest traz em `stale` as paradas há 14 a 29 dias, para a Faxina do `/bomdia`; a
  que teve sugestão com `rule` `faxina:*` nos últimos 7 dias fica de fora. Quem carrega
  a expiração é `waiting_on`; a atribuída por outra pessoa e nunca assumida não conta para ela
  (a saída dela é `not_mine`). Reabrir uma expirada é `tracker_reopen_action`.
- **Revisão** (`tracker_review`, no `/sextou`): retrato das abertas que a pessoa deve, os itens
  com mais de 30 dias ou a expirar, e quantas foram desistidas ou expiradas nas últimas 8 semanas (contagens, sem nota).
  A pessoa vê os dela; quem lidera, o agregado do time (`scope="time"`), sem itens nem número
  por pessoa; C-level, o da empresa e por área (`scope="empresa"`). Serve para destravar e
  calibrar o quanto se promete, nunca para ranquear ou cobrar.
- **Decidir**: `tracker_decide(decision_id, outcome, expect_question_contains)`. O desfecho vai
  para `## Decisões` da página que cita o `D-NNNN`.
- **Desfazer**: `tracker_reopen_action` / `tracker_reopen_decision` com o motivo. Nunca recrie.
- **Ler**: `tracker_digest` só no pacote do dia (a chamada conta como pacote aberto);
  `tracker_list_actions(requester|waiting_on, status)`, `tracker_list_decisions(decider, status)`.
- **Ler o `context`**: digest, listas e board vêm sem ele, para o pacote caber. Peça
  `include_context=true` em `tracker_list_actions` ou `tracker_list_decisions` só para os
  poucos itens que você vai discutir a fundo (investigar, preparar reunião, decidir, reescrever),
  com o filtro mais estreito que os cobre (pessoa, projeto, status). Nunca para varrer a lista
  inteira. A tela do item (`url`) mostra o `context` para a pessoa.
- **Ler uma OL a fundo**: `tracker_get_action(action_id)` traz o briefing em Markdown: estado numa
  frase, próximo passo, pronto, contexto, links, plano e a linha do tempo inteira (notas, cobranças,
  mudanças, fechamentos e reaberturas; a lista só traz as 3 últimas notas). Leia antes de cobrar,
  fechar, reatribuir ou responder sobre uma OL. Na lista, `state` é a mesma frase de estado; campos
  descritos como derivados (`overdue_by`, `age_days`...) o servidor calcula, não se gravam.
- **Saiu do seu acompanhamento**: o digest traz `moved_away`, ações abertas reatribuídas em
  que a pessoa deixou de ser `requester` ou `waiting_on` e não está mais em nenhum dos dois
  papéis. Passe `since` com o início da janela do pacote; sem ele, são as últimas 24h.
  O formato está no `/bomdia`. Só informa, não vira pendência nem cobrança.
  Sob demanda: `tracker_list_actions(formerly=me)`; com `status=all`, inclui as fechadas.
  Os dois respeitam a visibilidade atual: ter participado não garante acesso.
- **Projetos e updates**: criação, edição, cadência, rascunho e report seguem [projetos.md](projetos.md).
- **Eventos**: `tracker_record_event` para `note`, `follow_up_sent` (cobrança enviada),
  `follow_up_unanswered` (3º bump sem resposta), `process_step_changed` (o trabalho seguiu outro
  caminho que o processo ativo do Playbook; sem julgamento) e `decision_not_shared` (quem decidiu
  não quis promover; sem conteúdo).

<!-- agents -->
## Agentes pessoais

Só com as tools `personal_agent_*` (plano Agentes). Sem elas, ignore esta seção: não sugira agentes
nem preencha `personal_agent`, que o tracker recusa com `personal_agents_unavailable`.

- **Pedir o trabalho**: descubra com `personal_agent_list`; com o ok da pessoa, abra
  `tracker_create_action` com `waiting_on_email` do dono, `personal_agent` igual à `ref`
  publicada, o pronto confirmado em `done_definition`, o pedido no título (com os inputs, se couberem na linha), os demais inputs e o porquê
  no `context` e o link do pedido em `source_ref`. Valem as regras de abertura e duplicata.
- **Validar a referência**: o tracker confere a publicação ao criar ou definir `personal_agent`,
  por MCP ou HTTP. Agente não publicado retorna `unknown_personal_agent`. Dono diferente de
  `waiting_on_email` retorna `personal_agent_owner_mismatch`. Sem verificador do Playbook,
  retorna `personal_agents_unavailable`. Se o agente sair do ar, updates que omitem o campo
  continuam permitidos. Você pode limpar a referência ou trocar por uma publicada.
  Ao reatribuir, mantenha o dono consistente ou limpe o campo no mesmo update.
- **Sugerir**: se o problema descrito combina com a `description` de um agente publicado,
  proponha pedir o trabalho dele. Não abra a ação sem o ok da pessoa. Nada inicia sem o ok
  do dono; quem executa é a rotina `/meus-agentes`, e o `/bomdia` mostra o que espera por ele.
- **Notas do agente e o ok do dono**: quem roda o agente anota com `tracker_record_event(kind=note)`
  e põe no payload `agent` (a `personal_agent` da ação), `run_url` (link https da execução) e, quando
  o próximo passo espera o dono, `proposal {summary, tool, args, context}`: a chamada exata e o que
  já foi resolvido, para a próxima execução não refazer. O dono responde pelo botão Aprovar/Recusar
  na tela da ação (`via: web`). Pelo chat, só quando o dono disser: `tracker_record_event(kind=agent_approval,
  payload {proposal_id, decision: approved|rejected, note})`, que fica como `via: chat`. Uma resposta
  por proposta. Com `approved`, a próxima execução faz só o passo proposto, repetindo as conferências
  da definição (prévia nova). `args` leva só os argumentos da chamada; token de confirmação e
  `confirm` entram na hora de aplicar. Depois de agir, a nota leva `result {proposal_id, status:
  applied|verify_failed|context_changed|error, target_ref}` (uma vez por proposta, só depois do ok;
  `target_ref` é o id que o sistema de destino devolveu). É o histórico do agente.
- **Histórico do agente**: `personal_agent_usage` mostra, por ferramenta de gravação, propostas,
  aprovadas, recusadas, aplicadas, falhas e `clean_streak` (passos aprovados e aplicados em
  sequência). `routine_last_run_at` diz quando a rotina do dono rodou pela última vez (vazio:
  nunca). Admin vê todos; os demais, só os próprios. Com `suggest_autonomy`, sugira ao dono
  deixar aquele passo rodar sem pedir. A decisão é do dono, e o histórico é o relato do próprio
  agente: confira no sistema de destino pelo `target_ref` antes de dar mais autonomia.
- **Publicar o próprio**: siga `/novo-agente`, que entrevista, publica, testa e oferece a rotina
  `/meus-agentes` (uma tarefa agendada na conta do Claude da pessoa, a cada 3 horas).
  Em resumo: monte a definição Markdown com frontmatter (`name`, `description`,
  `inputs`, `tools`, `limits`, `approval`) e corpo. Cada input tem `name`, `description` e
  `required` opcional. Mostre à pessoa antes de `personal_agent_save(slug, text)`: vai rodar
  na sessão dela, com o acesso dela, sob responsabilidade dela. Fica no Playbook em
  `personal-agents/<e-mail>/<slug>.md`, sem identidade própria; não é um agente registrado.

<!-- /agents -->
## Visão do time

Use para **ajudar a destravar, nunca para cobrar**. O digest da própria pessoa traz
`team_stuck` com a árvore do time e até 5 itens. Siga o formato **Seu time** do `/bomdia`.

- **Sob demanda**: `tracker_team_stuck(scope="arvore")` traz a árvore inteira (padrão);
  `scope="direto"`, só os reportes diretos. `gestor` recebe o e-mail de um gestor abaixo de
  quem chama; C-level ou admin pode consultar qualquer gestor. `all=true` traz todo mundo,
  só para C-level ou admin.
- **Cada item**: `side` é `deve` (quem deve está no time) ou `espera` (quem pediu está no
  time e espera alguém de fora dele); `age_days` conta desde o pedido; `band` é `ate_7`,
  `de_8_a_30` ou `mais_30`; `days_without_bump` conta desde a última cobrança, ou desde o
  pedido se nunca cobrada. `overdue` diz se venceu; `overdue_reason` é `sla`, `due_at` ou
  `null` se não venceu. `unblocker` é quem deve, quem pode destravar.
- **Espera de terceiro** vem separada em `external`, contada em `totals.external`;
  não entra nos itens travados nem nos totais de abertas, vencidas e faixas de idade.
- **Pessoas**: pelo MCP, `people` vem vazio: não há total por pessoa, só os totais do time e
  os itens. Nunca ordene por volume, compare pessoas ou apresente como ranking.
- **Tela**: use o `url` da resposta, que preserva o escopo; a tela fica em `<tracker>/team`,
  no mesmo endereço base usado nos links dos itens.

## Sugestões, a medida de eficácia

Toda proposta de ação à pessoa (cobrar, fechar, decidir, criar issue, preparar reunião,
confirmar atribuição) é `tracker_create_suggestion(kind, text, rule, entity_type, entity_id)`.
`kind`, o mais específico: `nudge`, `close`, `escalate`, `decide`, `create_issue`,
`schedule_1on1`, `promote`, `pre_read`, `external_review`, `adoption`, `pr`,
`confirm_assignment`; `other` só se nenhum cabe. `rule`: o critério do Compass que motivou.
Item do tracker leva sempre `entity_type` e `entity_id`: o desfecho de `nudge`, `close`,
`confirm_assignment`, `external_review` e `decide` é inferido pelo que a pessoa fizer no item.
Resposta na sessão: `tracker_suggestion_outcome(followed | deviated | ignored, note)`, o registro do
agente sobre a própria sugestão (usada, usada com mudanças, não usada), não um julgamento da pessoa.
**No máximo 10 sugestões por pacote**, pela ordem da fila; o resto aparece só como
informação. Sugestão sem desfecho em 2 dias úteis expira sozinha: não pergunte pelas de dias
anteriores.

## Adoção do pacote do dia

A chamada de `tracker_digest` da própria pessoa grava o dia como aberto. A meta é por
semana: abrir o pacote nos dias úteis da semana menos 1 (4 de 5; 3 de 4 com feriado). Férias
e folga saem da conta e a meta cai junto. `digest.adoption.week` traz a semana até agora:
`expected_days`, a meta (`target`), `opened_days`, `missed` (dias que já passaram sem pacote),
`remaining_days`, `met` e `on_track` (ainda dá para bater). `last_week` traz a anterior.
O `opened_days` e o `missed` de fora são só histórico, em contagens: não fale em porcentagem. Sem `enough_data`, não
comente a semana.

- **Semana**: no máximo 1 dia útil sem pacote. Leia de `adoption.week`; `tracker_adoption`
  traz o mesmo bloco para a própria pessoa e para o time.
- **Dia sem pacote**: não pergunte o motivo. Férias, folga ou ausência que a própria pessoa
  contar: `tracker_add_absence`, com o ok dela, a única coisa que tira o dia da conta.

## Sem tracker

Se as ferramentas sumiram da sessão (`tracker_digest` ausente), peça à pessoa para
atualizar (refresh) o conector antes de seguir o caminho sem tracker. Confira novamente
as ferramentas depois do refresh; se continuarem ausentes, siga abaixo.

Ferramenta ausente ou erro em qualquer chamada:

1. Diga em uma linha que o tracker não respondeu.
2. **Ler**: não há cópia. O pacote sai sem a parte do tracker; o **Ficou aberto** do último
   `## Fechamento` em `wiki/daily/` serve de lembrete, marcado "de DATA, não conferido".
3. **Escrever**: o que a pessoa aprovou vai para `## Para o tracker` no `wiki/daily/` do dia,
   uma linha por operação, com a ferramenta e os campos:
   `- [ ] tracker_create_action {"title": "...", "context": "...", "waiting_on_email": "...", "sev": 2}`.
4. **Reproduzir**: a próxima skill com tracker procura `- [ ]` nessas seções dos últimos 7
   dias, reproduz em ordem (as regras valem) e troca a linha por
   `- [x] ... → [OL-NNNN](url) "contexto curto"`.
