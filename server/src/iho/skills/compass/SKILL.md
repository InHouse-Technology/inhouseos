---
name: compass
description: Lê ou atualiza o Compass de {{company}}, a direção que todo agente segue (direção do período, critérios de priorização, régua de delegação, sinais de gestão).
when: a pessoa pergunta "o que é prioridade agora", "qual a direção", pede para revisar a direção do período, ou digita /compass
aliases: direcao, direcao-do-periodo
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /compass

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

O Compass publicado é `wiki/compass.md` do Playbook, lido por `os_get_compass`. Ele
substitui as sugestões de `compass.md` naquilo que define, sem passar por cima das proibições
do protocolo. Responda na língua da pessoa. Leia o Compass inteiro antes de qualquer coisa,
e os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`).

## Ler (qualquer pessoa)

`os_get_compass`. Responda com a direção do período em ordem de peso e o critério que se aplica
à pergunta. Cite a versão e o head. Período vencido: use a última direção, avise em uma linha e
diga que alguém com permissão de publicar revisa. Sem Compass (`configured=false`): diga isso,
siga os padrões de `compass.md` com peso 1 para todos e aponte quem publica (admin ou C-level,
por esta skill ou pelo setup-os; com Compass publicado, também alguém nomeado em `editors:`).

## Atualizar

Este fluxo também começa quando a pessoa aceita a sugestão de atualizar o Compass
(`compass.md` → Prioridade declarada na conversa), com o conflito no item 2, 3 ou 4 da entrevista.

Antes da entrevista, chame `iho_whoami`: `compass_editor` diz se a pessoa pode publicar.
Publicar é `os_set_compass`: admin humano ativo, membro humano ativo C-level ou pessoa
humana ativa da empresa nomeada em `editors:` do Compass já publicado. Agentes não publicam.
Com `compass_editor=false`, siga a entrevista e o passo 2, e entregue o texto pronto para
uma dessas pessoas publicar.

Entrevista curta, uma pergunta por vez:

1. **Período**: até quando vale esta direção.
2. **O que precisa acontecer** neste período: até cinco projetos ou temas, peso 3. Para cada
   um: dono (e-mail em {{domain}}), slug no tracker (ou "criar") e por que agora, em uma linha.
3. **Importante, não urgente**: peso 2, mesma estrutura.
4. **O que sai** da direção anterior, se houver, e por quê.
5. **Mudou algum critério, limiar ou nível de delegação?** Só se a pessoa trouxer. Nenhuma
   mudança pode autorizar o que `compass.md` → Nunca proíbe.

Depois:

1. Releia o Compass agora (`os_get_compass`; `armadilhas.md`) e monte a nova versão sobre o
   texto lido: suba `version` (`AAAA-MM-DD.n`) e `period_end` se mudou, e acrescente uma linha
   em `## Histórico` dizendo o que mudou e quem decidiu. Nunca apague linha de histórico.
   Para nomear ou remover editor, altere `editors:` no front matter, uma lista YAML de e-mails
   (por exemplo, `editors: [pessoa@{{domain}}]`). Só quem já pode publicar faz essa alteração.
2. Mostre o documento novo inteiro. **Espere o ok.**
3. `os_set_compass(text, base_head=<head lido no passo 1>)`. Conflito: alguém publicou antes;
   releia, refaça sobre o texto novo e mostre de novo. Recusa por permissão: diga em uma linha
   e entregue o texto pronto.
4. Para cada projeto da direção: sem projeto no tracker (`tracker_list_projects`), ofereça o
   `/novo-projeto`; com projeto, espelhe a prioridade (peso 3 → prioridade 1, 2 → 2, 1 → 3) por
   `tracker_update_project(slug, priority)`. Quem pode publicar também pode mudar essa
   prioridade. Recusado: a linha do log diz que o espelho ficou pendente e com quem.
5. `wiki/log.md` do brain da pessoa: `## [AAAA-MM-DD] compass | <version>: <o que mudou>`,
   por `brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim).
