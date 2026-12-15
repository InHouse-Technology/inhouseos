---
name: atualizar-projeto
description: Monta o update do ciclo de um projeto (farol, o que mudou, ajuda da liderança, foco, término) a partir do que aconteceu desde o último, para o dono só confirmar; também mostra o report dos projetos para a reunião.
when: a pessoa diz "atualizar projeto", "update do projeto", "report de projetos", "como estão os projetos", ou digita /atualizar-projeto
aliases: update-do-projeto, report-de-projetos
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /atualizar-projeto

Antes de ler pessoas ou conteúdo de conectores, siga a conferência de domínio e o
consentimento de `company.md`: mostre o workspace, compare com {{account_domains}} e espere
o ok. Domínio diferente ou não verificável bloqueia leitura e oferta de importação.
Fonte que este ritual não conseguiu ler (sem conector nesta sessão, ou domínio que bloqueia) é
dita numa linha curta no topo: “Não lido hoje: Gmail”. Sem instrução para conectar nem link, e sem
repetir dentro das seções; como conectar se responde quando a pessoa pergunta (`company.md`).

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`), em especial
`projetos.md`.

## Qual projeto

- A pessoa disse o projeto: use o slug (`tracker_list_projects` se ela disse o nome).
- Não disse: `tracker_list_projects(status="active")` e fique com os que ela é dona. Mostre cada
  um com `update_status` (atrasado primeiro, depois a fazer, com o prazo) e faça o update dos
  que estão `due` ou `late`, um por vez. Nada a fazer: diga o próximo prazo em uma linha.
- Pediu o report: siga **Report da reunião de projetos** em `projetos.md` e pare.

## Update

Siga **Montar o rascunho do update** em `projetos.md`: base no último update, o que aconteceu
desde ele com fonte, rascunho dos campos, ok da pessoa, `tracker_post_project_update`. A régua
do projeto é o `kickoff` dele no tracker; com o campo vazio, a página antiga do projeto no
Playbook (`kickoff_ref`), só leitura. O update nunca grava no Playbook.
Mostre, junto com o rascunho do update, a linha que vai em `wiki/projects/<slug>.md` do brain
da pessoa (`DATA — farol — resumo`): página fora do `autosave`, então só é gravada com o ok que
aprova esse rascunho (`brain.md` → Anotações automáticas). Depois, a linha do `wiki/log.md`
`## [AAAA-MM-DD] update-projeto | <slug>: <farol>`, por `brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim). Pasta no disco: o backup
do fim de `brain.md`.
