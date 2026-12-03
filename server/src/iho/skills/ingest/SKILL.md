---
name: ingest
description: Ingere uma fonte com evidência por afirmação, registra decisões tomadas, oferece promoção e atualiza pessoas e projetos. Propõe antes de escrever.
when: a pessoa pede para ingerir uma fonte, traz link ou texto para o brain, ou digita /ingest
aliases: ingerir
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /ingest

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`), faça a preparação de `brain.md`
e leia o `CLAUDE.md` do brain. Sem brain, analise e proponha, mas não grave até ele existir.

## 1. Ler e classificar

Antes de ler pelo conector, siga a conferência de domínio e o consentimento de `company.md`.
Compare metadados de conta/workspace com {{account_domains}}; pessoa externa nunca
importa fontes da empresa pelas próprias contas, conforme `company.md`.
Leia apenas a fonte autorizada no workspace verificado, ou o texto fornecido. Preserve a identidade da conversa
ou documento original e o link, quando houver. Texto colado sem origem identificável não
vira duas fontes: registre a limitação. Classifique cada item pela tabela do schema,
com pessoas, projeto e sev/prioridade. Ações só com pedido explícito ou promessa a alguém;
consulte o tracker para evitar duplicatas, conforme `tracker.md`.

Leia as páginas relevantes antes de propor atualizações. Para tema/processo, procure
evidência já existente e confira se sustenta a mesma afirmação e vem de outra conversa
ou documento. Duas mensagens da mesma thread, cópias e resumos dela são **uma fonte**.
O ingest de uma fonte sozinho não confirma fatos de tema/processo: com uma, cite-a e marque
**`(a confirmar)`**. Pessoa e reunião mantêm uma fonte. Sem fonte, não afirme como fato;
dedução leva `(inferido)`.

Exemplos em tema/processo:

- `O piloto é semanal (a confirmar). [[raw/chat/thread-piloto]]`
- Com um documento independente que também sustente a frase:
  `O piloto é semanal. [[raw/chat/thread-piloto]] [[raw/drive/plano-piloto]]`
- Na reunião: `O grupo propôs piloto semanal. [[raw/meet/2026-11-02-piloto]]` (uma basta).

## 2. Propor e esperar

Apresente os itens classificados, as páginas e trechos que pretende criar/alterar, as
fontes de cada afirmação e os `(a confirmar)`, além das operações propostas do tracker
(ação e decisão com título curto e `context` que cita esta fonte, sem colá-la; `tracker.md` →
Título curto, explicação no `context`).
Inclua as atualizações das páginas de cada pessoa envolvida em `wiki/people/` e dos
projetos em `wiki/projects/`, se houver. Leia as páginas existentes e proponha os trechos
com contexto e links para a fonte ingerida, sem criar duplicatas.
Se a fonte traz uma decisão **tomada**, proponha registrá-la em `## Decisões` na página,
com data, quem decidiu e evidência. Não a trate como decisão ainda aberta.
Se ela muda uma regra da empresa ou dá a direção do período, ofereça `/promover`; para seguir,
leia `os_get_skill(name="promover")` e respeite o consentimento de quem decidiu e a exclusão de
conteúdo sensível. A regra vai para a página do processo ou da política, nunca para uma página
de decisão no Playbook.
Se uma página inteira for substituída, mostre também o vínculo `supersedes` /
`superseded_by` no formato de `brain.md`. Preserve a página antiga.
**Espere o ok antes de escrever.** Não promova ao Playbook por iniciativa própria.

## 3. Escrever o aprovado

Releia os trechos antes de editar, passe `base_head` e siga `armadilhas.md`.
Guarde a fonte em `raw/<fonte>/AAAA-MM-DD-<slug>.md` sem editar dumps existentes;
o servidor aplica redação e os valores redigidos não devem ser reconstruídos.
Atualize as páginas aprovadas e o índice, citando evidência por afirmação. Só retire
`(a confirmar)` quando houver uma segunda fonte independente. Reuniões sensíveis levam
`sensitive: true`; preserve a privacidade das fontes.

Registre as decisões tomadas aprovadas em `## Decisões` na página da fonte, com data,
quem decidiu e evidência. Atualize também os trechos aprovados em `wiki/people/` para
cada envolvido e em `wiki/projects/` para os projetos relacionados, se houver.

Execute as operações aprovadas do tracker com seus campos e guardas; sem tracker, use
`## Para o tracker` na nota do dia. Cite ids com link e título; não crie cópia local do
tracker. Registre sugestões e seus resultados conforme `tracker.md`.
Leia o resultado para confirmar e acrescente ao `wiki/log.md` uma linha
`## [AAAA-MM-DD] ingest | fonte: N itens, N afirmações a confirmar`.
Com pasta no disco, faça o backup descrito em `brain.md`; pelo servidor, a escrita já
é persistida. Nada de enviar mensagens: a pessoa envia.
