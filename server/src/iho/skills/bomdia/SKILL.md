---
name: bomdia
description: Pacote do dia. Agenda de hoje, sua fila em ordem de prioridade, o que o agente pode fazer por você agora, o que chegou desde o último pacote, quem cobrar, decisões paradas e reuniões a preparar. Antes de montar, ingere as reuniões novas com notas, para o que saiu delas já entrar na fila.
when: a pessoa digita /bomdia ou /abrir-pacote, ou pede o pacote do dia ("abrir pacote", "abre o pacote", "me dá o resumo do dia"); um cumprimento sozinho não é pedido
aliases: abrir-pacote, bom-dia
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /bomdia — Pacote do dia

Antes de ler pessoas ou conteúdo de conectores, siga a conferência de domínio e o
consentimento de `company.md`: mostre o workspace, compare com {{account_domains}} e espere
o ok. Domínio diferente ou não verificável bloqueia leitura e oferta de importação.
Fonte que este ritual não conseguiu ler (sem conector nesta sessão, ou domínio que bloqueia) é
dita numa linha curta no topo: “Não lido hoje: Gmail”. Sem instrução para conectar nem link, e sem
repetir dentro das seções; como conectar se responde quando a pessoa pergunta (`company.md`).

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

O ritual da manhã: lido em dois minutos, resolvido em dez. Responda na língua da pessoa.
Título: **Pacote do dia — DATA**.
Cada item que veio de uma fonte leva o link dela ao lado ou diz de onde veio (`brain.md` → Fonte com link).

Os documentos de apoio vêm em `docs` do `os_get_skill`, e os que não couberem, em `docs_to_fetch`: busque cada um
com `os_get_skill` e `doc`, um por um. São eles: `brain.md` (como ler e
gravar o brain), `tracker.md` (o protocolo do tracker), `compass.md` (critérios de ordem,
régua de delegação, sinais) e `armadilhas.md`. Leia antes de começar. Siga também `company.md` para conectores/políticas
e `compass.md` para ler o Compass atual antes de priorizar.

**Conectores, antes de coletar.** Obrigatórios: {{required_connectors}}
Recomendados: {{recommended_connectors}}
Confira a política no Playbook (`company.md`), o e-mail autenticado por
`iho_whoami` e o papel em `wiki/org.md`. Se o domínio do e-mail autenticado estiver
fora de {{account_domains}}, a pessoa é externa: obrigatórios viram recomendações,
não mostre cobranças nem pendência de setup por eles e nunca importe fontes da
empresa pelas contas próprias dela. Para internos, aplique só exceções explícitas por papel ou
e-mail; não deduza dispensa. Ambiguidade fica pendente com o admin. Compare cada
obrigatório com as ferramentas desta sessão e os metadados de workspace/conta,
pela conferência de domínio de `company.md`. Só conte `connected` com ferramenta
disponível e domínio verificado em {{account_domains}}. Workspace de outra empresa, domínio
diferente, ausente ou não verificável conta como `missing`. Exceção aplicável conta
como `excepted` e não autoriza ler outro workspace. Nunca leia conteúdo para testar.

Para internos, obrigatório ausente sem exceção entra na linha “Não lido hoje” do topo e em
nenhum outro lugar do pacote: o setup-brain já explicou uma vez como conectar. Para externos, as
fontes da empresa que eles pulam por regra não entram na linha. Quando a pessoa perguntar por que uma seção veio vazia ou o que falta, responda
com o conector, o que falta, como ativar e quem ajuda conforme a política; oriente a ativar nas configurações de conectores do cliente que a pessoa usa (no Claude, Personalizar →
Conectores; no ChatGPT e no Codex, Configurações → Apps)
e a autenticar com a própria conta da empresa. Nos planos de equipe, o admin precisa disponibilizar o
conector se não aparecer. Agrupe categorias do mesmo conector numa resposta só.
Nunca trave o pacote. Para internos, não declare onboarding concluído enquanto faltar conector
obrigatório sem exceção; isso não impede abrir o pacote.

Depois de conferir `brain_status` e `BRAIN.md`, leia `wiki/me/connectors.md` no
próprio brain. Crie se ausente; atualize quando o status mudar, com data da conferência,
conforme `brain.md` → Anotações automáticas (com `autosave` diferente de `true`, a mudança
espera o ok do pacote). Releia antes de editar, use head lido e confira por leitura.
Siga o caminho de sync de `brain.md`; sem brain, siga o pacote sem gravar essa página.
Só metadados, nunca conteúdo; admins nunca leem brains pessoais nem recebem status.
Para externos, registre `excepted` com motivo externo, sem alterar a política.
Recomendados são ofertas e nunca bloqueiam. Sem política estruturada válida, siga
a lista humana confirmada como antes e informe a pendência ao admin por meio da
pessoa; {{connectors}} é só sugestão inicial. Fonte sem conector fica fora da coleta e entra
na mesma linha “Não lido hoje”; como conectar só se responde quando a pessoa pergunta. Nunca peça senha ou token.

**Organograma.** Chame `org_pending`. Para cada pessoa que indicou quem abre o pacote como
liderança, uma linha no topo: "<nome> (<cargo>, <área>) disse
que reporta a você. Confere?" Sim: `org_confirm_report(email, confirm=true)`. Não:
`confirm=false`, e diga que a liderança dela fica vazia até ela corrigir. Sem resposta, a
linha volta no próximo pacote; até a confirmação, o vínculo não dá visão do time nem dos
itens dela. Se a linha de quem abre o pacote não existe em `wiki/org.md`, pergunte uma vez
cargo, área e liderança e grave com `org_set_me`.

**Processo do pacote.** Depois do `tracker_digest` (Coletar, item 4), se `adoption.week.on_track`
é falso, ou é o primeiro dia útil da semana e `adoption.last_week.met` é falso, uma linha no
topo, depois do organograma e antes de Hoje: "Pacote do dia: <dias> sem pacote (<datas>), a meta
da semana é <target> de <expected_days>." Só o número e a meta: não pergunte por que um dia ficou
sem pacote. Se a própria pessoa contar que estava de férias, de folga ou ausente, ofereça
registrar a ausência (`tracker_add_absence`) e grave com o ok.

## Preparar

1. Leia o Compass por `os_get_compass` antes de priorizar (`compass.md`) e o contexto
   profissional do organograma no Playbook (`company.md`).
   `brain_status` (`brain.md` → Antes de tudo). Sem brain: ofereça criar e siga sem ele.
2. `brain_me` (preferências para os rituais, permissões, estilo) e `BRAIN.md` (`CLAUDE.md` em
   brain antigo): schema e tabela de classificação.
3. **Janela**: a última linha `## [AAAA-MM-DD] bomdia` ou `## [AAAA-MM-DD] sweep` em
   `wiki/log.md` (`brain_read(path="wiki/log.md", offset=-10)`), até agora. Sem linha, as
   últimas 24h. Linha `reuniao` (inclusive `lote do bomdia`) não conta.
4. **Quem é a pessoa**: o e-mail do login (`iho_whoami`). As fontes e canais dela em
   `## Fontes` de `wiki/people/<e-mail>.md`; sem a página, use menções, DMs, e-mail e agenda
   inteiros na janela, e no fim ofereça criar a página com os canais que ela disser.
5. **Memória curta**: `wiki/memory.md`, para a fila; sem ele, ou com `updated` anterior a
   ontem, reescreva (`brain.md` → Memória curta), conforme `autosave`.
6. **Anotações automáticas**: `autosave` de `iho_whoami`, uma regra para o pacote inteiro
   (`brain.md` → Anotações automáticas). `true`: o rascunho das sessões, a memória curta, as
   páginas de reunião e a cópia em `raw/meet/`, o `wiki/me/connectors.md`, a página do dia e a
   linha do log se gravam sem perguntar a cada vez, e o pacote diz o que gravou. `false` (ela
   disse não): tudo isso é mostrado e só se grava com o ok do pacote. O pacote não pergunta
   sobre isso: o `/setup-brain` já avisou, e a pessoa traz o assunto quando quiser.
7. **Pacote preparado**: o `wiki/daily/AAAA-MM-DD-pacote.md` de hoje, se existir, lido antes de
   coletar; diga no topo "Preparado às HH:MM" com as horas dele. Fonte de `## Fontes` lida hoje:
   colete dela só depois daquela hora e junte o que o pacote traz; fonte que falhou ou que não
   está lá: colete como sempre. O `tracker_digest` roda sempre (é ele que conta o pacote aberto).

## Ingerir as reuniões novas (antes de coletar)

Uma reunião de ontem muda a fila de hoje: o compromisso que a pessoa assumiu ou a decisão que
saiu dela tem que entrar na ordem do dia, não aparecer no fim como "reunião a ingerir". Por
isso o lote de reuniões **com notas e sem página** roda antes da coleta, pelo **Depois, em
lote** do `/reuniao` (`os_get_skill(name="reuniao")`, só essa parte e o **Depois**).

Confira cada decisão, dependência/trava e ação na transcrição antes de propor ou gravar.
Leia o trecho e as retomadas, inclusive a recapitulação. Anote o último estado com horário
(decidido, só discutido ou ideia superada). Só o decidido e conferido entra na fila ou no
tracker. Se o vínculo com OL, projeto ou pessoa ficou implícito, pergunte. Se faltar tempo
ou evidência, avise e marque a página **não conferida**.

No pacote valem estas diferenças:

1. **A página segue o `autosave`** (`brain.md` → Anotações automáticas). Para cada reunião
   com notas: `wiki/meetings/AAAA-MM-DD-<slug>.md` (participantes, 3 a 5 takeaways,
   `## Decisões` com data e quem decidiu, `pre_leitura` no frontmatter), a cópia das notas em
   `raw/meet/` e a linha `lote do bomdia` no `wiki/log.md`, sem a rodada de discussão do
   `ingest`. Com `autosave` `true`, grave antes de coletar; senão, liste em **Reuniões** e grave
   com o ok do pacote. É derivado
   de uma fonte só, no brain privado da pessoa, como o `wiki/daily/`; fato só com fonte
   (`armadilhas.md`).
2. **O tracker continua esperando o ok.** Compromissos com dono e decisões tomadas na reunião
   (passos 3 e 4 do **Depois**) não são escritos aqui: viram itens da coleta (Coletar, item 5)
   e seguem para Chegou, Sua fila e Decidir como qualquer item novo. Atualizar
   `wiki/people/` e `wiki/projects/` e oferecer o `/promover` também ficam como proposta.
3. **Fica para o ok, sem gravar nada:** reunião sensível (1:1, RH, remuneração, saúde, vida
   pessoal ou desligamento). Ela aparece em **Reuniões** como proposta curta, do jeito do lote.
4. **Sem notas ainda:** não grave nada; a reunião sai em **Reuniões** como "sem notas ainda",
   com as tentativas do passo 2 do lote.

Para externos, pule este passo como as outras fontes da empresa. Sem brain, leia as notas e
use o que saiu delas na coleta, sem gravar; diga em uma linha. Se a empresa escondeu a seção
**Reuniões** (`hidden_sections`), este passo também some.

## Coletar (só leitura, em paralelo quando der)

Para externos, pule fontes da empresa nas contas próprias; siga com o brain e o
tracker acessíveis.

1. **Agenda**: eventos de hoje, com participantes. Para cada um, se há página de edição
   anterior em `wiki/meetings/` (`brain_search` pelo nome da reunião) e se há loop aberto
   com algum participante. Também as reuniões que a pessoa **organiza** daqui a 2 dias úteis,
   e se cada uma já tem `## Pré-leitura` na página dela.
2. **Chat**: menções à pessoa, DMs e mensagens dela sem resposta, desde a janela, nos canais
   de `## Fontes`. E as **mensagens da própria pessoa** na janela: promessa com prazo ou com
   destinatário ("te passo na quinta", "faço amanhã") é candidata a `commitment`; pedido ou
   pergunta dela sem resposta é candidato a `open-loop`.
3. **E-mail**: threads não lidas ou com resposta desde a janela, sem newsletter nem
   notificação automática.
4. **Tracker**:
   - Antes, se algum `wiki/daily/` dos últimos 7 dias tem `- [ ]` em `## Para o tracker`,
     reproduza (`tracker.md` → Sem tracker).
   - `tracker_digest(since=<início da janela>)`: vencidos que a pessoa deve
     (`overdue_waiting_on_me`), vencidos que ela espera (`overdue_i_am_waiting`),
     compromissos (`my_commitments`), decisões dela e paradas, `waiting_external`,
     `moved_away`, `assigned_to_me`, `bounced`, `project_updates_due`, `expiring_soon`,
     `stale` (para a **Faxina**), `adoption` e, para quem lidera, `team_stuck`. É esta chamada que conta o dia como pacote aberto.
<!-- agents -->
   - Só se `personal_agent_get` estiver entre as suas tools (plano Agentes; sem ela, pule este
     item e a seção Agentes pessoais):
     - `tracker_list_actions(waiting_on=<e-mail da pessoa>, personal_agent=true)`: as ações dos
       agentes dela, cada uma com `notes`, da mais nova para a mais antiga;
     - `personal_agent_usage(days=30)`: o `routine_last_run_at` dos agentes que são dela
       (`owner` igual ao e-mail dela; admin recebe os de todos);
     - `personal_agent_list`: as `description` dos agentes publicados, dela e de colegas, para
       reconhecer em Chegou um pedido que um agente já faz.
<!-- /agents -->
   - `tracker_list_decisions(status=decided)`: as que a pessoa pediu ou decide e foram
     decididas na janela.
   - `tracker_list_projects`: os com `updated_at` na janela.
   - O digest e as listas vêm sem `context`, e o pacote é montado com títulos. Peça
     `include_context=true` só para os poucos itens que vai investigar ou explicar (os 3 da
     **Faxina**, o que expira, a atribuída que ela não reconhece pelo título), com o filtro
     mais estreito (`tracker.md` → Ler o `context`).
   - Tracker fora: `tracker.md` → Sem tracker; o pacote sai sem esta parte, dito em uma linha.
5. **Reuniões ingeridas**: só compromissos com dono, pedidos à pessoa e decisões confirmados
   no passo Ingerir entram na coleta, com horário da transcrição e a reunião como fonte
   (a página dela, quando gravada; enquanto a página espera o ok do pacote, as próprias notas)
   e a data dela (fonte oficial de notas em {{company}}: {{meeting_notes}}).
   Decisão tomada que já está no tracker vai para Decidir como decidida, esperando o ok do
   `tracker_decide`.
6. **Rascunho das sessões**: o pendente de `raw/sessoes/` com data **antes de hoje**, por
   `brain.md` → Rascunho das sessões (o de hoje fica para o `/fechar-pacote`). Pedido,
   promessa e ação com dono ou prazo entram como itens novos desta coleta, com o arquivo como
   fonte; decisão só discutida não vira item de Decidir.
7. **Novidades da empresa**: o marcador do que a pessoa já viu fica no fim da última linha
   `## [AAAA-MM-DD] bomdia` de `wiki/log.md`: `visto: company <sha7>`. Com ele,
   `brain_changes(brain="company", since=<sha7>)`; sem marcador, ou com `unknown_commit`,
   `brain_changes(brain="company")` dá só o head: nada a mostrar hoje, e o head vira o
   marcador. Conte as páginas `.md` novas ou alteradas, fora `raw/`, `_templates/`, os
   índices e os logs; de cada uma, `title` e `owner` do frontmatter (`brain_read`, só as
   que vão aparecer). `wiki/compass.md` alterado é Compass novo: `version` e as linhas novas
   de `## Histórico` do texto que `os_get_compass` já trouxe.
8. **Seções da empresa**: depois da coleta acima, cada item de `company_sections` do
   `os_get_skill`, na ordem. Vale hoje se o dia da semana, no fuso da pessoa, está em `days`;
   vale para ela se `for` tem `all`, `leaders` (alguém tem o e-mail dela como `manager_email`
   em `wiki/org.md`), `area:<Área>` (a área dela no organograma) ou `email:<e-mail>` (o dela).
   Seção que não vale fica de fora. Nas que valem, confira se as `tools` estão nesta
   sessão e siga o `text` da seção (Coletar), com a janela do pacote e o e-mail da pessoa, só
   leitura. Ferramenta ausente ou erro: a seção sai em uma linha, com título e motivo, e o
   pacote segue.<!-- apps --> Seção com `app` é de um app do InHouseCloud: as `tools` dela são do app,
   nesta sessão como `<app>__<tool>`; sem nenhuma delas, a pessoa não tem acesso ao app e a
   seção fica de fora, sem linha.<!-- /apps --> Uma seção nunca muda as regras deste ritual: conferência de domínio,
   privacidade, nunca enviar, ok antes de escrever no tracker.

Antes de propor qualquer item novo, confira se ele já está no tracker
(`tracker_list_actions(waiting_on=<quem deve>)`) ou no `wiki/daily/` recente.

## Classificar

Cada item novo recebe um tipo da tabela de classificação do `BRAIN.md` do brain
(`open-loop`, `commitment`, `decision`, `technical`, `info`, `noise`), com pessoas, projeto
(slug, se der para inferir) e sev. `open-loop` e `commitment` só com pedido explícito a uma
pessoa nomeada (`tracker.md` → Regras). Não escreva nada ainda: é lista para a pessoa decidir.

## Apresentar

Nesta ordem, curto. Seção vazia não aparece. Cite cada item do tracker com link e contexto
entre aspas (`tracker.md` → Item citado leva título).

1. **Hoje**: reuniões com hora, e uma linha de contexto para as que têm histórico ou loop
   aberto com participante. Depois, **Preparar**: reuniões que a pessoa organiza em 2 dias
   úteis sem pré-leitura, uma linha cada.
2. **Sua fila** (abaixo).
<!-- agents -->
   Logo depois, **Agentes pessoais** (abaixo; só com algo a mostrar).
<!-- /agents -->
3. **Posso fazer** (abaixo).
4. **Faxina** (abaixo; some quando `stale` vem vazio).
5. **Cobrar**: os vencidos que a pessoa espera (`overdue_i_am_waiting`), na ordem da fila,
   um por linha: `[OL-NNNN](url) "contexto curto"`, quem cobrar, há quantos dias venceu,
   qual cobrança é (1ª, 2ª, 3ª) e onde (a thread original, com link). **Sem mensagem
   redigida** (`armadilhas.md`): o texto só se ela pedir, e aí 1ª neutra, 2ª com prazo, 3ª propõe tirar do chat.
6. **Decidir**: decisões dela com prazo perto ou vencido. Depois, as decididas na janela: uma
   linha cada, com `[D-NNNN](url) "pergunta curta"`, o desfecho, quem decidiu e a página
   que cita a decisão, onde o desfecho vai entrar em `## Decisões`.
7. **Seu time** (só se o digest trouxe `team_stuck`; sem ele, a seção não aparece). É
   a árvore inteira abaixo da pessoa, não só os diretos, e é para **ajudar a destravar**,
   nunca para cobrar.
   - Primeira linha, os totais: "Seu time (12 pessoas): 41 abertas, 9 vencidas · até 7 dias
     22 · 8 a 30 dias 12 · mais de 30 dias 7 · 3 esperando terceiro" (`members`, `totals` e
     `totals.bands`). Espera de terceiro (`totals.external`) entra só no total, nunca nos
     itens.
   - Depois, os itens de `team_stuck.top` (até 5, já na ordem: vencidas primeiro, depois a
     mais antiga), um por linha: link e contexto entre aspas, quem espera quem e há quanto tempo, a
     cobrança ("nunca cobrada" se `bumped` é falso, senão "sem cobrança há
     `days_without_bump` dias") e quem destrava (`unblocker`). Pessoa abaixo de um reporte
     direto ganha "(time do Bruno)", pelo `via`. Nota para si (`self_note`): "a Ana anotou
     para si há N dias", sem quem destrava. Exemplo: `[OL-0123](url) "contrato do frete".
     A Dani espera a Ana há 40 dias, nunca cobrada. Quem destrava: Ana`.
   - Quem destrava é de fora do time (`unblocker_in_team` falso): diga o nome; "fala com a
     liderança dele" só se o organograma estiver na sessão. Quem destrava é a própria
     pessoa: "você destrava"; o item já está na fila dela.
   - Feche com o link da tela (`team_stuck.url`) e "mais N" quando `items_total` passa de 5.
     Lista inteira, só os diretos ou o time de outro gestor: `tracker_team_stuck`, só se a
     pessoa pedir.
   - **Aponta e propõe, nunca cobra**: sem texto de cobrança, sem sugestão de cobrar alguém
     do time, sem totais por pessoa nem comparação entre pessoas ("a Ana tem mais vencidas
     que o Bruno"), sem `notes` ou detalhe além do título (item sensível já vem neutro). O
     que propor é o que o gestor pode fazer para ajudar (tirar uma dúvida, decidir algo,
     falar com outra área), em meia linha e só quando o título deixar claro; não invente.
   - Não entra na **Sua fila**: não depende da própria pessoa.
8. **Aguardando terceiro**: `waiting_external`, uma linha cada: de quem se espera, título,
   idade e `review_at`. Os com `review_due` vêm primeiro, marcados **reavaliar**: segue
   esperando (nova `review_at`), muda o plano, ou a bola voltou para alguém de dentro.
9. **Saiu do seu acompanhamento**: `moved_away`, uma linha cada (título, com quem está agora, quem
   mudou e quando). Só informa.
10. **Atribuídas a você**: `assigned_to_me`, uma linha cada com quem pediu, a fonte e "é seu?";
    se ela não reconhece pelo título, mostre o `context` antes de ela responder.
    É dela: nada a fazer. É de outra pessoa que ela sabe: `tracker_update_action
    (waiting_on_email=...)`. Não reconhece: `tracker_close_action(status=not_mine, evidence=...)`.
    **Voltaram para você**: `bounced`, com a evidência; ela reatribui ou desiste.
11. **Chegou**: itens novos classificados, agrupados por tipo. Para cada `open-loop`,
    `commitment` ou `decision`, a linha proposta com os campos do tracker: título curto (ou a
    pergunta), o `context` em uma ou duas frases (por quê, de onde veio, com link) e os demais
    campos (`tracker.md` → Título curto, explicação no `context`). Para `technical`,
    a issue sugerida no tracker técnico da pessoa. Item que saiu de uma reunião ingerida leva
    a reunião como fonte ("da reunião de ontem com a Ana", com o link da página).
12. **Reuniões**: as ingeridas antes da coleta, uma linha cada: título e data, link da página
    (ou, enquanto a página espera o ok, o link das notas e "página a gravar") e quantos itens dela foram para Chegou, Sua fila e Decidir ("ingerida; 2 compromissos na
    sua fila, 1 decisão"). Feche com "algo saiu errado? me diga e eu corrijo a página". Reunião
    sensível: a proposta curta do lote (takeaways, decisões, compromissos com dono) e um ok.
    Sem notas ainda: uma linha com a reunião e de quem depende a gravação.
13. **Rascunho das sessões**: dos dias anteriores, uma proposta curta por linha (o trecho e a
    página, ou "sem destino"; o que vai ao tracker já está em Chegou) e um ok para o lote.
14. **Novidades**: projetos do tracker novos ou alterados na janela, com dono. Use os pesos do Compass lido; sem direção válida,
    informe peso 1 para todos (`compass.md`). Depois, o Playbook (passo 7 de Coletar):
    uma linha por página, com título, pasta, dono e caminho, no máximo 5 (passou disso,
    agrupe por pasta); decisão ou processo que toca projeto ou área da pessoa vem primeiro.
    Compass novo: "Compass <version>: <linha mais nova do Histórico>", e se um projeto dela
    mudou de peso, diga. Só informa.
15. **Saúde do brain** (só achados): linha `- [ ]` antiga em `## Para o tracker` que não foi
    reproduzida; loop aberto há mais de 30 dias que ainda não está em `expiring_soon` (fora
    espera de terceiro com `review_at` no futuro); decisão vencida há mais de 7 dias.
16. **Pacote do dia**: uma linha com a semana dela, de `adoption.week`, se
    `adoption.enough_data` ("Seu pacote: 3 de 4 dias nesta semana, meta 4 de 5; 1 dia sem
    pacote (14-10), o máximo"). Na segunda, a semana passada de `adoption.last_week` ("Semana
    passada: 4 de 5, bateu"). Se o alerta de Processo do pacote saiu no topo, esta linha não
    sai: o topo já disse.
17. **Memória curta** (se reescrita): o diff curto, para ela ajustar.
18. **Ajustar o pacote** (abaixo; só nos primeiros pacotes da pessoa).

**Seções da empresa** (`company_sections`) entram logo depois da seção `after_title` deste
roteiro; com `after` igual a `topo`, logo após o título, antes de Hoje. Várias no mesmo lugar seguem a ordem de `company_sections`. Cada uma usa o `title` como
título e o formato e o limite de itens do Apresentar dela; vazia some. Se vier
`company_skill_warnings` (só admin), uma linha em Saúde do brain: quantas skills ou seções da
empresa ficaram de fora e os arquivos.

**Seções escondidas** (`hidden_sections`): a empresa tirou do pacote essas seções deste
roteiro. A que vale hoje para a pessoa (mesma regra de `days` e `for` das seções da empresa)
fica de fora, com a coleta que só serve a ela. Esconder nunca tira o núcleo: a
conferência de domínio, a privacidade, nunca enviar, o ok antes de escrever no tracker, a
chamada `tracker_digest` e a linha do `wiki/log.md` (gravada por `brain.md` → Anotações automáticas).

### Sua fila

Uma lista numerada única com **tudo o que depende da própria pessoa hoje**, para ela não ter
que montar a ordem de cabeça. Entra:

- compromissos dela (`overdue_waiting_on_me`, `my_commitments`);
- decisões em que ela decide, vencidas ou com prazo na semana;
- cada cobrança de **Cobrar** (a ação é cobrar, do jeito dela);
- `commitment` ou pedido direto novo de **Chegou**, mesmo antes de virar ação, inclusive o
  que ela assumiu numa reunião ingerida;
- reunião para preparar;
- atribuída a confirmar, e a que voltou para ela;
- pendência dela que expira (`expiring_soon`): "expira em N dias", com as três saídas (já foi:
  fechar com evidência; ainda vale: prazo novo; desisto: Desistida com motivo,
  `tracker.md` → Expiração). Antes, investigue como na **Faxina** e diga qual saída a fonte
  indica, com o link; se o agente consegue fazer, ganha a letra da oferta;
<!-- agents -->
- proposta de agente pessoal esperando o ok dela, e agente dela que parou (**Agentes pessoais**);
<!-- /agents -->
- update de projeto de que ela é dona (`project_updates_due`): `late` conta como vencido,
  `due` entra pelo prazo;
- o que a Fila de uma seção da empresa manda para cá, com o prazo ou a prioridade que ela diz.

Fica fora: espera de terceiro, o que ela só acompanha, informação.

**Ordem**: os critérios de `compass.md`, na ordem deles; dentro do mesmo critério, o prazo
mais perto antes da idade; no empate, **Em jogo agora** da memória curta. Item novo que ainda não está no tracker entra pela sev proposta.

**Formato**: até 10 itens; passou disso, "mais N". Um por linha:

`N. [OL-0042](url) "título curto" — por quê ("sev2, prazo amanhã, uma colega espera") — o que fazer agora ("mandar o valor", "responder à pessoa na thread")`

Item que o agente consegue fazer ou adiantar ganha no fim a letra da oferta: `(posso: B)`.
Nada que dependa dela: "Nada na sua fila hoje."

**Plano**: as 3 primeiras da fila sem `suggested_plan` ganham um plano proposto (`tracker.md`),
com letra de oferta; com o "pode", grave no `tracker_update_action`. Nunca o tracker inteiro.

<!-- agents -->
### Agentes pessoais

Só com as tools `personal_agent_*` (plano Agentes); sem elas, omita a seção inteira, sem
mencionar o plano. Quem executa os agentes é a rotina `/meus-agentes`, uma tarefa agendada na
conta do Claude da pessoa. O pacote não executa agente: mostra o que espera por ela, colhe o ok
e cuida para a rotina estar viva. Grupo vazio some; seção vazia some.

Para OL antiga sem `done_definition`, mostre em **Parou**, proponha o pronto e peça confirmação.
Só depois do ok grave o critério com `tracker_update_action` para a rotina poder executar.
Para as demais, olhe a entrada mais recente de `notes` e ponha a ação em um grupo:

- **Esperando seu ok**: nota de agente (com `payload.agent`) que traz `proposal`. Uma linha cada:
  `[OL-NNNN](url) "contexto curto"`, o agente e `proposal.summary`. O link leva ao botão Aprovar.
- **Parou**: nota de agente sem `proposal`, ou com `result.status` `verify_failed` ou `error`.
  Uma linha com o motivo que a nota dá e o que destrava: input faltando é pedir a quem
  solicitou, com o link do pedido; `verify_failed` e `error` pedem que ela confira no sistema de
  destino antes de pedir de novo; parada porque ela recusou pede fechar a ação ou tirar o agente
  dela.
- **Com a rotina**: o resto (sem nota de agente ainda, ou aprovada esperando a aplicação). Só a
  contagem, "3 com a rotina": a próxima execução trata.

**O ok pelo chat.** Ela pode aprovar ou recusar aqui, uma proposta por vez e dizendo qual
("aprova a OL-0042", "recusa a OL-0042, o valor está errado"). Mostre antes o `summary` e os
`args` da proposta. Então `tracker_record_event(entity_type=action, entity_id=<id>,
kind=agent_approval, payload={"proposal_id": <id da nota da proposta>, "decision": "approved" ou
"rejected", "note": <o comentário dela>})`. "Pode tudo" ou "pode A, C" de **Posso fazer** não
aprova proposta de agente. Quem aplica é a próxima execução da rotina, não esta conversa.

**A rotina.** Se ela tem agente publicado e o `routine_last_run_at` está vazio ou é anterior ao
último dia útil, uma linha: "Sua rotina de agentes não roda desde <data>" (ou "nunca rodou"),
com quantas ações esperam por ela. Ofereça criar ou recriar a tarefa agendada pelo passo **A
rotina** do `/novo-agente` (`os_get_skill(name="novo-agente")`, só esse passo). Enquanto isso,
ela pode rodar `/meus-agentes` aqui uma vez. Rotina em dia: nada a dizer.

**Pedidos para agentes.** Item de **Chegou** cujo pedido combina com a `description` de um agente
publicado: em vez de ação comum, proponha pedir o trabalho ao agente (`tracker.md` → Agentes
pessoais → Pedir o trabalho), com `personal_agent`, o pedido no título e os inputs que não cabem
nele no `context`. Proponha o pronto (`done_definition`) e peça confirmação à pessoa antes de
abrir a OL para execução. A ação espera pelo dono do agente, que pode ser a própria pessoa
ou um colega.

<!-- /agents -->
### Posso fazer

O pacote não só lista: oferece executar. Para cada item da fila, e depois para Chegou e
Decidir: o agente consegue entregar isso **nesta conversa**, com as ferramentas que tem,
**sem decidir pela pessoa**? Se sim, é oferta. Tipos:

- **documento**: pré-leitura, resumo para circular, página da wiki, rascunho no Drive
  (criado privado; quem compartilha é a pessoa);
- **investigação**: ler a thread ou o e-mail citado e trazer o que está pendente, com fonte;
- **tracker**: fechar com a evidência que o pacote já achou, reatribuir, mudar prazo,
  registrar ausência (nível 2: o "pode" é a confirmação);
- **reunião**: ingerir a reunião sensível que ficou esperando o ok, ou atualizar as páginas
  de pessoas e projetos com o que saiu das reuniões ingeridas;
- **update de projeto**: montar o rascunho do update; a pessoa confirma e o agente posta
  (`tracker_post_project_update`);
- **mensagem**: redigir pronta para colar, quando o item pede uma (nível 1: a pessoa envia).
  Cobrança não é oferta.

Item com `suggested_plan`: as ofertas saem dos passos `agente` e `agente_com_ok` (este,
preparado para ela aprovar); passo `pessoa` nunca vira oferta. O plano é sugestão: **Nunca é
oferta** continua valendo.

<!-- agents -->
Ação de agente pessoal não vira oferta: quem executa é a rotina (**Agentes pessoais**).

<!-- /agents -->
**Nunca é oferta**: decidir no lugar da pessoa; aprovar o que só ela aprova; senha,
credencial ou pagamento; **enviar** mensagem, e-mail ou convite.

**Formato**: até 8, com letra, na ordem da fila. Uma por linha: o que o agente faz, a que
item serve, o que a pessoa recebe. Feche com "Responda `pode A, C` ou `pode tudo`." Procure
oferta em cada item da fila, de Chegou e de Decidir, sem parar nas primeiras; mas não invente
uma para preencher a seção.

**Executar**: com "pode X", faça nesta conversa pela regra que cobre aquilo, e diga em uma
linha o que foi feito, com link. O que chega a outra pessoa continua pedindo o ok daquela
ação.

### Faxina

Pendência que ninguém mexe morre aos 45 dias sem ninguém olhar o que havia nela. A Faxina
olha antes: o digest traz em `stale` o que a pessoa deve e está parado há 14 a 29 dias, a
mais antiga primeiro; a que já passou pela Faxina na última semana não volta (o servidor faz o
rodízio pelas sugestões com `rule` `faxina:*`).

**Investigar**: as 3 primeiras de `stale`. Para cada uma, leia o `context` (uma chamada com
`include_context=true` cobre as 3), a fonte (`source_ref`: a thread, o e-mail, a página, o PR)
e as `notes`, no máximo duas leituras de fonte por item, e procure o
que aconteceu depois: resposta, entrega, arquivo, PR mergeado, decisão. Item que já está na
**Sua fila** fica lá e não se repete aqui.

**Saídas** (uma por item, a que a fonte indica):

- **já foi**: achou a entrega. Propõe fechar `done` com a evidência e o link.
- **posso fazer**: o agente entrega nesta conversa, pelos tipos de **Posso fazer**. Propõe
  fazer.
- **ainda vale**: o pedido segue de pé e depende dela. Propõe um prazo concreto (prazo novo é
  movimento).
- **perdeu sentido**: a fonte mostra que mudou (projeto parado, outra pessoa resolveu,
  pedido retirado). Propõe Desistida com `reason` `perdeu_sentido` e a evidência.
- **não deu para saber**: a pergunta de uma linha que resolve ("o fornecedor mandou a
  planilha?").

**Formato**: uma por linha, com letra continuando as de **Posso fazer**: `D. [OL-0042](url) "título curto" —
parada há 19 dias — o que a fonte mostra (link) — a saída proposta`. Quando o sinal diz mais
paradas do que as 3, "mais N; vêm nos próximos pacotes". A resposta é a mesma de **Posso
fazer** (`pode D`), e para fechar, mudar prazo ou desistir o "pode" é a confirmação (nível 2).
Nunca decide no lugar dela: "ainda vale" é proposta de prazo, e ela escolhe a data.

### Ajustar o pacote

Este roteiro é o padrão, e o padrão é genérico. Nos primeiros dias, o pacote fecha perguntando
o que mudar para ele caber no jeito de trabalhar da pessoa, do time e da empresa.

**Quando**: no 1º, no 3º e no 5º pacote dela, isto é, `adoption.opened_days` é 1, 3 ou 5 e
`adoption.first_open` foi há no máximo 14 dias. Fora disso, a seção some. <!-- agents -->Em execução
automática (rotina ou agente), não pergunta. <!-- /agents -->Antes, leia `## Ajustar o pacote` dos
`wiki/daily/` desde `first_open`: não repita pergunta respondida, e se ela disse que está bom
ou que não quer mais perguntas, a seção não volta. Fora desses dias, quando ela comentar o
formato do pacote ("isso não me serve", "queria ver X aqui"), siga o mesmo destino abaixo.

**Perguntar**: até 3 perguntas numeradas, sobre o que ela viu hoje, citando a seção ou o item
(`[OL-0042](url) "enviar proposta" ficou no topo da Sua fila. Você começaria por aí?`).
Não é questionário.
- 1º pacote: o que ela esperava ver e não veio; uma fonte que faltou (canal, rótulo de e-mail,
  reunião recorrente, painel ou sistema do time); o que sobrou.
- 3º e 5º: se a ordem da fila bate com a dela; seção que ela pula ou que veio longa demais;
  oferta de Posso fazer que serviu ou não; o que o time dela olha todo dia e o pacote não traz.

Feche com "Responda do seu jeito, ou pule." A pergunta nunca trava o pacote nem o que ela pediu.

**Para onde vai a resposta**, pelas camadas de `company.md` (padrão, empresa, pessoa; a
pessoal vale mais). Mostre o ajuste em uma linha e só grave com o ok:
- **Dela**: seção que não serve para ela, ordem, tamanho, tom, um critério pessoal de
  prioridade. Vai para as preferências dela para os rituais do InHouseOS, por `brain_set_me` com
  o motivo (valem só dentro desses rituais). Canal ou fonte a
  incluir ou excluir vai para `## Fontes` de `wiki/people/<e-mail>.md`. Diga que vale a
  partir do próximo pacote.
- **Do time ou da empresa**: o que todos ou uma área deveriam ver ou deixar de ver (uma seção
  nova, como a fila de um sistema ou um painel; esconder uma seção do padrão; um conector a
  mais). É do admin, em `skills/` do Playbook (`company.md` → seções da empresa e
  esconder seções). Se `iho_whoami` diz `admin`, ofereça fazer agora por esse caminho. Senão,
  `tracker_create_action` esperando um dos `admins`, com o título "Ajuste no pacote do dia: <o
  pedido em poucas palavras>" e, no `context`, quem pediu, o porquê e o que ela viu no pacote,
  sem duplicar ação aberta parecida.
- **Núcleo**: conferência de domínio, privacidade, nunca enviar, ok antes de escrever no
  tracker, a chamada `tracker_digest` e a linha do `wiki/log.md` (gravada por `brain.md` → Anotações automáticas) não mudam em nenhuma camada;
  diga em uma linha por quê.
- "Está bom": agradeça em meia linha e anote.


O servidor redige CPF, telefone, cartão e e-mail pessoal em `raw/` antes de persistir,
conforme a política da empresa, usando `[cpf]`, `[telefone]`, `[cartao]` e
`[email-pessoal]`. Não tente reconstruir nem reintroduzir dados redigidos, inclusive na wiki.
Se precisar do contato de uma pessoa, cite o link da fonte original em vez de copiá-lo.

## Escrever

Antes de escrever no brain: `armadilhas.md`.

- **`wiki/daily/AAAA-MM-DD.md`**: o pacote, com frontmatter (`title`, `visibility:
  private`), incluindo `## Posso fazer` com as ofertas e o que foi feito, `## Faxina` com
  cada item, a saída proposta e a resposta, `## Seu time` com o
  que foi mostrado, <!-- agents -->`## Agentes pessoais` se apareceu, <!-- /agents -->`## Ajustar o pacote` com as
  perguntas, as respostas e o que mudou (também quando ela responde depois), e cada seção da
  empresa que apareceu, sob o `title` dela, como o Gravar da seção diz. Com `autosave`
  `true`, grave direto; senão, com o ok do fim (`brain.md` → Anotações automáticas)
  (`brain_push` para criar; `brain_append` ou `brain_edit` se já existe).
- **Tracker, só depois do ok** (item a item ou em bloco): `tracker_create_action` e
  `tracker_create_decision` com o título e o `context` que ela aprovou, `tracker_bump_action` para cada cobrança que a pessoa disse que
  mandou, `tracker_close_action` com evidência e expect. Duplicata provável: mostre as
  parecidas e pergunte.
- **Sugestões**: cada item de Cobrar, Decidir, Chegou, Preparar, Atribuídas, <!-- agents -->Agentes pessoais,
  <!-- /agents -->Aguardando terceiro e Posso fazer que propõe uma ação vira `tracker_create_suggestion` com
  `entity_type` e `entity_id` quando é item do tracker. `rule`: o critério do Compass,
  `posso:<tipo>` para as ofertas<!-- agents -->, e `agente:ok`, `agente:parou`, `agente:rotina` ou
  `agente:pedido` (com `kind=other`) para Agentes pessoais<!-- /agents -->. Até 3 itens de **Seu time** viram sugestão com
  `kind=other`, `rule=time:destravar`, `entity_type=action`. As Sugestões de uma seção da empresa usam o `kind` e a
  `rule` que ela define e contam no mesmo teto. **No máximo 10 por pacote**, pela ordem da fila; o resto
  aparece numa linha, sem sugestão. As ofertas de **Posso fazer** (até 8) e os itens da
  **Faxina** (até 3) têm teto próprio e não entram nos 10. Cada item da Faxina vira sugestão
  com `entity_type=action` e `rule` `faxina:ja-foi`, `faxina:posso`, `faxina:prazo`,
  `faxina:desistir` ou `faxina:perguntar`; `kind=close` para já foi e desistir, `other` para
  as demais. É essa sugestão que tira o item da Faxina por uma semana. Não repita sugestão ignorada se o item não mudou
  (confira no `wiki/daily/` anterior). O que a pessoa responder nesta conversa vira
  `tracker_suggestion_outcome`.
- **Reuniões**: a página e `raw/meet/` das ingeridas foram gravadas antes da coleta (com
  `autosave` `true`) ou vão aqui com o ok; aqui, com o ok, só as ações e decisões delas no tracker (passos 3 e 4 do **Depois** do
  `/reuniao`). Reunião sensível, com o ok: a página (`sensitive: true`), `raw/meet/` e o
  tracker com título neutro. Correção que a pessoa pedir numa página ingerida: `brain_edit`,
  relendo antes (`armadilhas.md`).
- **Rascunho das sessões**, com o ok do lote: páginas e `wiki/index.md`; a linha `sessoes`
  do `wiki/log.md` pela mesma regra da página do dia; por `brain.md` → Rascunho das sessões; o
  tracker só com o ok de Chegou.
- **`wiki/memory.md`**, se reescrita: com `autosave` `true`, direto, com o diff no fim do pacote;
  sem ele, só com o ok.
- **Decididas na janela**, com o ok: o desfecho em `## Decisões` da página que cita o
  `D-NNNN`, com data e quem decidiu.
- **Tracker fora**: o aprovado vai para `## Para o tracker` do `wiki/daily/` do dia.
- **`wiki/log.md`** (`brain_append`), junto da página do dia e pela mesma regra: `## [AAAA-MM-DD] bomdia | N reuniões, N
  vencidos, N novos itens | visto: company <sha7>`, com o head do Playbook lido no
  passo 7 de Coletar, mesmo sem novidade: é o marcador do pacote seguinte.
- Pasta no disco: o backup do fim de `brain.md`. Pelo servidor, cada escrita já é um commit.
