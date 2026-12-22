---
name: reuniao
description: Prepara uma reunião (quem participa, o que está aberto com cada um, decisões pendentes, edição anterior, pré-leitura de quem organiza) ou ingere as notas de uma que acabou, uma por vez ou em lote.
when: a pessoa pede para preparar uma reunião, montar a pré-leitura, processar ou ingerir as notas de uma reunião, ou digita /reuniao
aliases: preparar-reuniao, pre-leitura
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /reuniao

Antes de ler pessoas ou conteúdo de conectores, siga a conferência de domínio e o
consentimento de `company.md`: mostre o workspace, compare com {{account_domains}} e espere
o ok. Domínio diferente ou não verificável bloqueia leitura e oferta de importação.
Fonte que este ritual não conseguiu ler (sem conector nesta sessão, ou domínio que bloqueia) é
dita numa linha curta no topo: “Não lido hoje: Gmail”. Sem instrução para conectar nem link, e sem
repetir dentro das seções; como conectar se responde quando a pessoa pergunta (`company.md`).

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`), o `BRAIN.md` do
brain e o Compass (`compass.md`). Ações e decisões seguem `tracker.md`: o tracker é a única
fonte, sem cópia no brain. Descubra qual reunião: a que a pessoa nomeou ou a próxima da
agenda. Pergunte se é **antes** ou **depois** quando a hora não deixar óbvio.
Cada item que veio de uma fonte leva o link dela ao lado ou diz de onde veio (`brain.md` → Fonte com link).

**Layout da empresa:** os caminhos do Playbook citados aqui são o padrão. Se o Playbook
tem `CLAUDE.md` na raiz, as pastas, modelos, índice, log e tipos de página de lá
mandam; as regras do que pode subir, do consentimento e do sensível continuam valendo.

## Antes

Só leitura. Monte um brief curto:

1. Participantes e, para cada um: a página em `wiki/people/`, se existir; as ações abertas com
   ele (`tracker_list_actions(waiting_on=<e-mail dele>)`); o que a pessoa deve a ele
   (`tracker_list_actions(waiting_on=<eu>, requester=<e-mail dele>)`). Sem tracker, diga em
   uma linha que as pendências ficaram de fora.
2. Projeto ou tema da reunião: página em `wiki/projects/` ou `wiki/topics/` do brain da
   pessoa; o projeto no tracker (`tracker_list_projects`: kickoff e estado); e os processos e
   políticas do tema no Playbook (`brain_search(brain="company", query=<tema>)`), com as regras
   em vigor. Páginas antigas de decisão ou de projeto no Playbook são arquivo histórico: servem
   de contexto, só leitura.
3. Edição anterior da mesma reunião em `wiki/meetings/`: decisões e o que ficou de fazer.
4. `tracker_list_decisions` com cada participante como `decider`.
5. E-mails e threads recentes com esses participantes que ainda não viraram página.
6. **Projetos**: se é a reunião de acompanhamento de projetos (ou de uma área com projetos em
   pauta), `tracker_project_report` e o roteiro de **Report da reunião de projetos** em
   `projetos.md`. Projeto em pauta de outra reunião: o último update dele
   (`tracker_list_project_updates(slug, limit=1)`).

Entregue: **pauta sugerida**, **o que cobrar**, **o que decidir** e **o que eu prometi**.
As listas do tracker vêm sem `context`. Escolhidos os itens que vão para a pauta (em geral
poucos), peça `include_context=true` com o mesmo filtro só para eles e use o porquê e, nas
decisões, as opções; o resto entra pelo título (`tracker.md` → Ler o `context`).
Não escreva nada no brain, a menos que a pessoa peça para salvar o brief; a linha do
`wiki/log.md` segue `brain.md` → Anotações automáticas.

### Pré-leitura

Se a pessoa **organiza** a reunião e ela está a 2 dias úteis ou mais, o brief vira pré-leitura
(`compass.md` → Sinais de gestão). Se o Playbook tem um processo de pré-leitura em
`wiki/processes/` ou um roteiro em `wiki/rituals/`, siga-o e diga qual. Ofereça, e só com o ok:

1. Salve o brief em `wiki/meetings/AAAA-MM-DD-<slug>.md` sob `## Pré-leitura`, com a pauta, o
   contexto de cada item, as decisões que a reunião precisa tomar e o que cada participante
   precisa trazer. Fato só com fonte (`armadilhas.md`); item sem fonte vira pergunta.
2. Redija a mensagem para circular no canal ou thread da reunião, curta, com o texto da
   pré-leitura ou o link do documento, pedindo comentário até a véspera. A pessoa envia.
3. Registre `tracker_create_suggestion(kind=pre_read, rule=pre-leitura)` e o desfecho quando
   ela disser se enviou.

Reunião que a pessoa não organiza: só o brief; se não chegou pré-leitura de quem organiza,
diga isso em uma linha.

## Depois

Antes de editar arquivo do brain: `armadilhas.md`.

1. Fonte oficial de notas em {{company}}: {{meeting_notes}}. Ache as notas da reunião (criadas
   na data, título com o nome da reunião). Outra fonte de notas que a pessoa tenha só
   complementa: a oficial manda, e o que vier da outra é marcado em `sources`. Só a outra
   fonte: use, marque e anote na página que as notas oficiais não existem. Sem notas: avise e
   ofereça tentar mais tarde. Nunca peça para instalar ou pagar ferramenta de notas.

   **Conferência na transcrição** (também no lote, antes da proposta ou do `autosave`):

   - Use o resumo como ponto de partida. Para cada decisão, dependência/trava ou ação,
     busque o assunto na transcrição. Leia o trecho, a sequência, as retomadas posteriores
     e a recapitulação final. Evite ler a transcrição inteira por padrão.
   - Vale o último estado explícito. Procure “na verdade”, “dá para simplificar” e
     “então, para retomar”. Dê mais peso à recapitulação que à primeira menção.
   - Classifique cada item na proposta e na página com o horário da fala que sustenta o
     estado final. Só **decidido** (decisão tomada, trava vigente, pedido ou compromisso
     confirmado) pode entrar na fila ou no tracker, seguindo as regras de aprovação.
     Preserve o horário no `context` da ação ou no `outcome` da decisão.
     **Só discutido** e **ideia superada** ficam como contexto, fora de `## Decisões`.
     Se às 09:12 disseram “precisamos esperar o laudo” e às 09:28 “vamos seguir sem laudo”,
     registre `[09:28] ideia superada — esperar o laudo`, sem abrir uma pendência.
   - Só vincule o assunto a uma OL, projeto ou pessoa se a reunião explicitou a relação.
     Mesmo que o tracker sugira um vínculo, faça uma pergunta e deixe o vínculo em aberto.
   - Sem tempo, transcrição, horário ou evidência suficiente para conferir algum item,
     diga o que faltou e marque a página **não conferida**. Deixe os itens não conferidos
     fora das decisões, travas e ações, mesmo com o ok do lote.

2. Siga o `ingest` deste servidor (`os_get_skill(name="ingest")`) com essa fonte: discutir,
   depois escrever em `wiki/meetings/AAAA-MM-DD-<slug>.md`.
3. Decisões tomadas na reunião: `tracker_decide(decision_id, outcome,
   expect_question_contains)` se já estavam no tracker; senão, só `## Decisões` da página,
   com quem decidiu. Decisão que muda uma regra da empresa ou dá a direção do período: ofereça
   o `/promover`, que leva a regra ao processo ou à política, ou sugere o Compass.
4. Compromissos assumidos viram ações (`tracker_create_action`, `waiting_on_email` de quem
   prometeu, `requester_email` de quem pediu), pelas regras de `tracker.md`: título curto, e no
   `context` o que foi combinado e por quê, com a página da reunião como origem (link, sem colar
   as notas).
5. Reunião 1:1 ou que toca RH, remuneração, saúde ou vida pessoal: `sensitive: true` no
   frontmatter; no tracker, título neutro e `context` sem o conteúdo da conversa.
6. Anote na página se houve pré-leitura (`pre_leitura: sim | não` no frontmatter). Se o Playbook
   tem processo de pré-leitura marcado como ativo e a pessoa organizava a reunião sem
   pré-leitura: `tracker_record_event(kind=process_step_changed)`, sem julgamento.
7. `wiki/log.md`: `## [AAAA-MM-DD] reuniao | <título> | N decisões, N ações`, por
   `brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim).

## Depois, em lote

O `/sextou`, o `/bomdia` e o `/fechar-pacote` ingerem as reuniões **com notas e sem página**
sem a pessoa precisar lembrar de rodar o `/reuniao`. Quando a pessoa pedir o lote por aqui,
ou uma dessas skills mandar para cá, siga estes passos.

**Por quê:** a janela das skills anda, as notas não. As notas às vezes chegam horas depois; se
o critério fosse só "reunião da janela", a nota atrasada nunca mais seria vista.

1. **Quais**: a união de duas listas nos **últimos 7 dias corridos** (no `/sextou`, desde a
   segunda da semana anterior), independente da janela de quem chamou:
   - eventos da agenda que a pessoa aceitou ou organizou, já terminados, com outro
     participante (fora: foco, bloqueio pessoal, evento recusado);
   - notas de reunião sem evento correspondente, criadas no período.
   Sai da lista o que já tem página em `wiki/meetings/` com a mesma data e título (confira
   pelo frontmatter, não só pelo nome do arquivo) e o que tem linha `sem notas` ou
   `sem ingest` no `wiki/log.md`.
2. **Fonte**: siga o passo 1 do **Depois**, inclusive a **Conferência na transcrição**.
   Sem notas ainda, não escreva nada. Liste em "sem notas ainda". A próxima skill tenta
   de novo enquanto a reunião estiver nos 7 dias. Após três tentativas sem notas,
   pergunte uma vez se houve gravação. Se não houve, anote `sem notas` no log.
   Reunião que a pessoa não quer ingerir: `## [AAAA-MM-DD] reuniao | <título> | sem
   ingest (a pedido)`.
3. **Proposta, uma por reunião, curta**: 3 a 5 takeaways, decisões tomadas (com quem decidiu),
   compromissos com dono (a ação que viraria no tracker, com título e `context`) e o que é
   `info` ou `noise`. 1:1, RH,
   remuneração ou pessoal: marque `sensitive` e diga isso. Fato só com fonte. Reunião de dias
   anteriores: diga a data.
4. **Um ok para o lote**: a pessoa aprova tudo, por reunião, ou corta item. Só então escreva,
   pelos passos 2 a 6 do **Depois**.
5. Uma linha no `wiki/log.md` por reunião ingerida: `## [AAAA-MM-DD] reuniao | <título> (lote
   do <bomdia|fechamento|sextou>) | ...`. Toda linha do log deste lote (inclusive `sem notas` e
   `sem ingest`) segue `brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim). O backup fica para o fim da skill que chamou.

**No `/bomdia` o lote vem antes.** O pacote roda o lote antes de coletar,
para o que saiu das reuniões já entrar na fila do dia. Ali a proposta (passo 3) e o ok do
lote (passo 4) valem só para o tracker: a página, `raw/meet/` e o frontmatter (passos 2 e 6
do **Depois**, sem a discussão do `ingest`) são gravados direto só com `autosave` `true` (senão esperam o ok do pacote, `brain.md` →
Anotações automáticas), e os compromissos e decisões
(passos 3 e 4 do **Depois**) entram no pacote como itens novos, esperando o ok de lá. Reunião
sensível segue este lote inteiro, com proposta e ok antes de gravar qualquer coisa.
