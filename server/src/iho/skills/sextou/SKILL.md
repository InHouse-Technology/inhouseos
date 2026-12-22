---
name: sextou
description: Fecha a semana. Revisão das pendências antigas e do que foi desistido, pacotes abertos, o que foi feito (fechados, decisões, reuniões, updates de projeto), reuniões com notas sem página, rascunho das sessões a organizar, o que escapou do pacote no chat, o que ficou aberto e o que vem na próxima semana; grava wiki/weekly/ e revisa a memória curta (wiki/memory.md).
when: a pessoa digita /sextou, ou pede para fechar a semana ("fechar a semana", "resumo da semana")
aliases: fechar-a-semana, resumo-da-semana
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /sextou

Antes de ler pessoas ou conteúdo de conectores, siga a conferência de domínio e o
consentimento de `company.md`: mostre o workspace, compare com {{account_domains}} e espere
o ok. Domínio diferente ou não verificável bloqueia leitura e oferta de importação.
Fonte que este ritual não conseguiu ler (sem conector nesta sessão, ou domínio que bloqueia) é
dita numa linha curta no topo: “Não lido hoje: Gmail”. Sem instrução para conectar nem link, e sem
repetir dentro das seções; como conectar se responde quando a pessoa pergunta (`company.md`).

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

Fecha a semana para a segunda começar limpa. Só roda quando a pessoa pede; nada agendado.
Pode rodar em qualquer dia: a semana é a de hoje, de segunda (`SEG`) até hoje; a próxima
semana vai da segunda seguinte até a sexta. Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`) e o Compass (`compass.md`). Antes de editar arquivo do brain:
`armadilhas.md`.

Prepare como no `/bomdia` (`brain_status`, `BRAIN.md`, e-mail do login). Se já existe
`wiki/weekly/AAAA-Www.md` desta semana (semana ISO), atualize a página em vez de criar outra,
e diga isso em uma linha.

**Não chame `tracker_digest`**: ele conta como pacote aberto. Leia o tracker por
`tracker_list_*` e `tracker_adoption`, como no `/fechar-pacote`.

Os rituais `lint`, `sweep` e `reuniao` citados abaixo vêm deste servidor: pegue o passo a
passo com `os_get_skill(name=...)` e siga só a parte indicada.

## Coletar (só leitura)

1. **Pacote do dia**: `tracker_adoption(person=<eu>)`: de `week`, os dias da semana com
   pacote aberto e os sem pacote, contra a meta da semana (`tracker.md` → Adoção). Linhas `bomdia`
   e `fechamento` de `wiki/log.md` na semana, para dizer quantos dias foram fechados.
2. **O que foi feito**:
   - `tracker_list_actions(requester=<eu>, status=all)` e
     `tracker_list_actions(waiting_on=<eu>, status=all)`: as fechadas na semana (`closed_at`
     na semana, sem repetir a que aparece nas duas), com a evidência.
   - `tracker_list_decisions(decider=<eu>, status=all)`: decididas na semana.
   - `wiki/meetings/` com data na semana: título e a decisão principal.
   - `wiki/log.md`: linhas `promover`, `ingest`, `reuniao` e `sweep` da semana.
   - **Updates de projeto**: dos projetos ativos de que a pessoa é dona
     (`tracker_list_projects(status="active")`), o `update_status` e o update da semana
     (`tracker_list_project_updates(slug, since=SEG)`), pelo `projetos.md`.
3. **Revisão das pendências**: `tracker_review()`: o retrato (`snapshot`), os itens para
   revisar (`to_review`: o que ela deve com mais de 30 dias ou que expira em até 14) e os
   fechamentos das últimas 8 semanas (`weeks`, `total`). Quem lidera: também
   `tracker_review(scope="time")`, o agregado da árvore dela; C-level e admin:
   `tracker_review(scope="empresa")`, o agregado e por área. Erro de permissão nesses dois: a
   pessoa não lidera, e a parte do time não aparece.
4. **Ficou aberto**: `tracker_list_actions` com `requester` = eu e com `waiting_on` = eu
   (`status=open`), e `tracker_list_decisions(decider=<eu>, status=open)`. Separe o que a
   pessoa deve, o que ela espera dos outros e o que espera de terceiro (`waiting_external`).
   O que já está em `to_review` não se repete aqui.
5. **Próxima semana**:
   - agenda da próxima semana: reuniões aceitas ou organizadas, com outro participante; as
     que a pessoa organiza e ainda não têm `## Pré-leitura` em `wiki/meetings/`;
   - ações com SLA vencendo na próxima semana, `review_at` de espera de terceiro e prazos de
     decisão;
   - projetos dela com prazo de update na próxima semana.
6. **Sinais da semana** (`compass.md` → Sinais de gestão), só os que valem para a pessoa:
   gestor sem 1:1 com reporte há 21 dias (organograma em
   `wiki/org.md` do Playbook e agenda), reunião recorrente com 3 edições sem decisão.
7. **Saúde do brain**: a revisão do `lint` (`os_get_skill(name="lint")`), só leitura. Se já
   houve linha `lint` no `wiki/log.md` nesta semana, só o que mudou desde ela. O rascunho das
   sessões pendente não entra aqui: já está no passo 9.
8. **Reuniões com notas e sem página**: desde a segunda anterior, pelo critério de
   **Depois, em lote** do `reuniao` (`os_get_skill(name="reuniao")`). Fonte oficial de notas
   em {{company}}: {{meeting_notes}}. Aqui, só leitura.
   Confira cada decisão, dependência/trava e ação na transcrição antes de propor ou gravar.
   Leia o trecho e as retomadas, inclusive a recapitulação. Anote o último estado com horário
   (decidido, só discutido ou ideia superada). Só o decidido e conferido entra na fila ou no
   tracker. Se o vínculo com OL, projeto ou pessoa ficou implícito, pergunte. Se faltar tempo
   ou evidência, avise e marque a página **não conferida**.
9. **Rascunho das sessões**: o que falta organizar em `raw/sessoes/`, por `brain.md` →
   Rascunho das sessões: o que o `/fechar-pacote` não organizou na semana, de qualquer data.
10. **Escapou do pacote**: desde a segunda (ou desde a última linha `sweep` do `wiki/log.md`,
   se for mais nova), o passo **Coletar** do `sweep`, só no chat (canais de `## Fontes` da
   página da pessoa, DMs e DMs em grupo) e só para três coisas:
   - pergunta ou pedido da pessoa que ficou sem resposta de quem foi pedido;
   - promessa dela com prazo ou dono ("te passo na quinta") sem sinal de feita;
   - pedido dirigido a ela, com ou sem menção, que ela não respondeu.
   Descarte o que já está no tracker, no `wiki/daily/` ou no `wiki/weekly/` da semana, e
   aplique as preferências da pessoa (`brain_me`). Classifique como o `sweep`.
11. **Seções da empresa**: cada item de `company_sections` do `os_get_skill`, na ordem, pela
    regra de `company.md` → Rodar uma seção, com a semana como janela. Só leitura.
12. **Memória curta**: o `wiki/memory.md`, o `## Fechamento` de cada `wiki/daily/` da semana e o
    `wiki/overview.md`, se existir (`brain.md` → Memória curta).
<!-- agents -->
13. **Agentes pessoais**: só se `personal_agent_usage` estiver entre as suas tools (plano
   Agentes); sem ela, pule este passo e a seção Agentes pessoais, sem mencionar o plano.
   - `personal_agent_usage(days=30)`: os agentes que são dela (`owner` igual ao e-mail dela;
     admin recebe os de todos), com `track_record` por ferramenta de gravação e
     `routine_last_run_at`.
   - `tracker_list_actions(waiting_on=<eu>, personal_agent=true, status=all)`: nas ações com
     nota na semana, as propostas recusadas (com o comentário do `agent_approval`) e os
     `result` `verify_failed` e `error` (com o que a nota diz).
   - **Candidatos a agente**: nas ações em que ela é `waiting_on`, de 30 dias para cá e sem
     `personal_agent`, o mesmo pedido 3 vezes ou mais: mesmo verbo e objeto, no mesmo sistema,
     resolvido com os mesmos passos. Descarte o que um agente publicado já faz
     (`personal_agent_list`) e o candidato que ela recusou num `wiki/weekly/` anterior.
<!-- /agents -->

## Apresentar

Cada item que veio de uma fonte leva o link dela ao lado ou diz de onde veio (`brain.md` → Fonte com link).
Título **"Sextou — semana de DD/MM"**. Curto, cada item do tracker com link e contexto entre aspas
(`tracker.md` → Item citado leva título). Nesta ordem:

1. **Revisão das pendências** (logo depois do título):
   - **Retrato**, uma linha: "Você tem 23 abertas: 9 atrasadas, 6 com mais de 30 dias, 3
     expiram nas próximas 2 semanas." Zero abertas: "Nada aberto com você."
   - **Revisão em bloco**: cada item de `to_review`, uma linha, com idade e "expira em N dias"
     quando `expires_in` vier, e as três saídas: **já foi** (fecha `done` com evidência),
     **ainda vale** (prazo novo, que conta como movimento) ou **desisto** (Desistida, com
     `reason` `desistencia` ou `perdeu_sentido`, `tracker.md` → Desistida). A pessoa responde
     em bloco ("1 e 3 já foram, 2 vale até dia 30, o resto desisto"); item sem resposta fica
     como está. Até 10; passou disso, os 10 que expiram antes e "mais N".
   - **Investigar antes**: os 5 primeiros da revisão em bloco passam pela investigação da
     **Faxina** do `/bomdia` (o `context`, numa chamada com `include_context=true` para os 5, a
     fonte e as `notes`, até duas leituras de fonte por item). A linha traz a
     saída que a fonte indica, com o link ("já foi: PR mergeado em 12/11"), e o que o agente
     consegue fazer nesta conversa vira oferta com letra (`pode A`). Quem decide continua sendo
     a pessoa; a investigação só poupa a ela o trabalho de lembrar.
   - **Fechamentos**, uma linha com os números das 8 semanas (`total`): "3 desistidas e 2
     expiradas em 21 fechadas", e a tendência pelas `weeks` ("subindo", "estável", "caindo").
     Sem fechada: a linha some. Se desistidas e expiradas sobem, diga uma vez, sem sermão, que
     talvez esteja prometendo mais do que cabe. Não há nota nem porcentagem.
   - Quem lidera: uma linha com o agregado do time (`scope="time"`): retrato e fechamentos, sem nomes,
     sem comparar pessoas. C-level: a da empresa e uma por área. Ninguém mais vê esses números.
2. **Pacote do dia**: "abriu 5 de 5, fechou 3".
3. **Feito na semana**: até 8 linhas, o que mais pesa primeiro (projeto de peso maior na
   direção, decisão antes de tarefa). Agrupe o miúdo.
4. **Updates de projeto**: uma linha por projeto de que a pessoa é dona: farol do update da
   semana, ou "sem update" com o prazo. `due` ou `late`: o rascunho pronto (`projetos.md` →
   Montar o rascunho do update) para ela confirmar e o agente postar ali mesmo.
5. **Ficou aberto**: primeiro o que a pessoa deve (com idade e de quem é o pedido), depois o
   que ela espera, depois espera de terceiro, sem repetir o que está na Revisão. Item
   entregue em parte: trocar o título para o que falta ou dividir (`tracker.md` → Entrega
   parcial).
6. **Próxima semana**: por dia, as reuniões que importam e o que vence. Reunião que a pessoa
   organiza sem pré-leitura: ofereça o `/reuniao` antes (`tracker_create_suggestion`,
   `kind: pre_read`, `rule: pre-leitura`).
7. **Sinais**: uma linha cada, só se houver.
8. **Saúde do brain**: os achados do lint, um por linha, com a correção proposta. Nada
   achado: "brain em ordem" em uma linha.
9. **Reuniões sem página**: o **Depois, em lote** do `reuniao`, aqui mesmo: uma proposta
   curta por reunião e um ok para o lote. Sem notas: a reunião e de quem depende.
10. **Rascunho das sessões**: como no `/fechar-pacote`, uma proposta curta por linha e um ok
    para o lote; tracker só como proposta, e decisão só discutida não vira decisão. Nada
    pendente: a seção some.
11. **Escapou do pacote**: o resultado do passo 10 de **Coletar**, nas listas do `sweep`, cada
   item com link e a evidência ("sem resposta desde 30-09"), e o que vai ao tracker com título
   curto e `context`. Um ok para o lote. Nada
   escapou: uma linha.
<!-- agents -->
    Logo depois, **Agentes pessoais**: uma linha por agente dela, com o nome e, em 30 dias, propostas,
    aprovadas, recusadas, aplicadas e falhas (`verify_failed` mais `error`). Depois, só o que
    pede atenção:
    - **Recusa ou falha vira ajuste**: para cada recusa ou falha da semana, o que a definição
      deveria dizer para não repetir (um limite, uma checagem, um passo), com o trecho proposto.
    - **Mais autonomia**: ferramenta com `suggest_autonomy`, em uma linha: "<agente>:
      <ferramenta> aprovada e aplicada N vezes seguidas, sem falha". O histórico é o relato do
      próprio agente: proponha conferir uma amostra no sistema de destino pelo `target_ref`.
      Toda gravação continua pedindo o ok; é um sinal, e a decisão é dela.
    - **Rotina parada**: `routine_last_run_at` vazio ou anterior ao último dia útil. Uma linha e
      a oferta do passo **A rotina** do `/novo-agente` (`os_get_skill(name="novo-agente")`).
    - **Candidatos a agente**: até 2, uma linha cada, com o pedido, quem pede, quantas vezes em
      30 dias e as ações citadas nesse formato. Ofereça criar o agente com o `/novo-agente`, agora ou depois.
    Sem agentes dela e sem candidato, a seção some.
<!-- /agents -->
12. **Três prioridades para segunda**: proposta sua, na ordem da fila do `/bomdia`
    (`compass.md` → Critérios), contando o que entrou por **Escapou do pacote**. Não é
    compromisso até a pessoa dizer que é.
13. **Memória curta**: a revisão funda do `wiki/memory.md`, mais que a do dia. Sai o que saiu
    de pauta na semana (projeto parado, pendência fechada, pessoa com quem ela não falou mais);
    sobe o que voltou em 3 dias ou mais dos fechamentos e do rascunho das sessões (item que
    ficou aberto, pessoa, preferência que ela repetiu ou corrigiu). O diff curto, por `brain.md`
    → Memória curta: com `autosave` `true`, gravado e mostrado para ela ajustar; sem ele, no ok
    com o resto.
14. **Para aprender**: `os_features(purpose="week")`, até 2 recursos que ela ainda não usa e de que
    ninguém falou, os novos primeiro. Um por linha: o título, o que faz em meia linha e o pedido para
    colar (`ask`), entre aspas. Sem item, ou com `tips` `false` ("sem dicas"), a seção some. "Agora
    não" para um item: `os_tips(not_now=<id>)`. Não entra na página da semana.

**Seções da empresa** (`company_sections`) entram logo depois da seção `after_title` deste
roteiro (`topo`: logo após o título, antes da Revisão), com o `title` e o formato do Apresentar
delas; vazia some. A Fila de uma seção entra nas Três prioridades. **Seções escondidas**
(`hidden_sections`): a que vale hoje para a pessoa fica de fora, com a coleta que só
serve a ela; o núcleo (conferência de domínio, privacidade, nunca enviar, ok antes de
escrever, a linha do `wiki/log.md` (gravada por `brain.md` → Anotações automáticas)) nunca se esconde. Se vier `company_skill_warnings` (só
admin), uma linha em Saúde do brain: quantas ficaram de fora e os arquivos.

## Escrever

- `wiki/weekly/AAAA-Www.md`: o resumo acima, com frontmatter (`title: "Sextou — semana de
  DD/MM"`, `created`, `updated`, `tags: [weekly]`, `sources`, `visibility: private`). Com `autosave`
  `true`, direto; senão com o ok (`brain.md` → Anotações automáticas).
- Tracker: só com o ok, como no `/fechar-pacote` (fechar com evidência, sugestões e seus
  desfechos, `tracker_post_project_update` do update confirmado). Nada de ação nova para as
  prioridades de segunda.
- Revisão: com o ok do bloco, cada saída com `expect_title_contains`: já foi,
  `tracker_close_action` com a evidência; ainda vale, `tracker_update_action` com o `due_at`
  novo; desisto, `tracker_close_action(status=wontfix, reason=...)` (`perdeu_sentido` com a
  evidência de uma linha). Item proposto e não respondido vira `tracker_create_suggestion`
  com `kind: close` e `rule: revisao`.
- Seções da empresa: o Gravar de cada uma, sob o título dela, na página da semana.
- Reuniões: com o ok, páginas e tracker pelo **Depois, em lote** do `reuniao` (linha
  `reuniao ... (lote do sextou)` no log), antes de gravar a página da semana.
- Rascunho das sessões: com o ok, o **Rascunho das sessões** de `brain.md` (páginas,
  `wiki/index.md`, tracker aprovado e a linha `sessoes` do `wiki/log.md`), antes de gravar a
  página da semana. O arquivo em `raw/sessoes/` fica como está.
- Escapou do pacote: com o ok, o passo **Escrever** do `sweep`. A linha
  `## [AAAA-MM-DD] sweep | semanal (sextou) desde DATA: N itens, N loops novos, N fechados,
  N decisões` no `wiki/log.md`, mesmo com zero itens, segue `brain.md` → Anotações automáticas
  como a página da semana: ela abre a janela do próximo sweep.
- Lint: só com o ok, item por item ou em lote, e a linha `## [AAAA-MM-DD] lint | N achados,
  N corrigidos` no `wiki/log.md`.
<!-- agents -->
- Agentes pessoais: ajuste de definição só com o ok. Releia com `personal_agent_get`, mostre a
  definição inteira com a mudança e grave com `personal_agent_save`. Ajuste, autonomia e
  candidato viram `tracker_create_suggestion` com `kind=other` e `rule` `agente:ajuste`,
  `agente:autonomia` ou `agente:novo`. Candidato recusado fica escrito na página da semana,
  para não voltar.
<!-- /agents -->
- `wiki/memory.md`: a reescrita da revisão, com o `updated` de hoje, depois de gravar a página
  da semana, por `brain.md` → Anotações automáticas (`autosave` `true`: direto, com o diff; sem
  ele, com o ok).
- `wiki/log.md` (`brain_append`), junto da página da semana e pela mesma regra: `## [AAAA-MM-DD] sextou | pacotes N/5, N fechados,
  N decididas, N abertos; revisão N itens (N já foram, N prazo novo, N desistidas); próxima
  semana: <o mais importante>`.
- Pasta no disco: o backup do fim de `brain.md`.
