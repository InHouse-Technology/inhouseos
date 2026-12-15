---
title: Projetos (kickoff, update do ciclo, fechamento)
---

# Projetos: kickoff, update do ciclo e fechamento

Protocolo único para `/novo-projeto`, `/atualizar-projeto`, `/fechar-projeto`, o pacote do dia,
o fechamento do dia e o `/sextou`.

Princípio: **cobra-se o dono do projeto, não a tarefa.** O update é a foto do projeto no ciclo,
não uma lista de tarefas. Tarefa técnica fica no tracker técnico da empresa; ação entre
pessoas, no tracker.

## Onde mora cada coisa

| O quê | Onde |
|---|---|
| Kickoff inteiro (objetivo, problema, solução, metas, resultados esperados, pessoas, riscos, links) | tracker, campo `kickoff` do projeto (markdown) |
| Fechamento (veredito sobre o problema, entregas, resultados medidos e remedição, legado, pendências, aprendizados, links) | tracker, campo `closing` do projeto (markdown) |
| Dono, membros, prioridade, datas, cadência de update e resumo do kickoff (`objective`, `primary_goal` e `goals`, as metas secundárias, `expected_results`, `area`) | tracker (`tracker_create_project` / `tracker_update_project`) |
| Updates do ciclo (histórico) | tracker (`tracker_post_project_update`), só cresce |
| Report da reunião de projetos | tracker (`tracker_project_report`) |
| Decisões do projeto, e as que só valem dentro dele | tracker, decisões com `project=<slug>` |
| Processos que o projeto criou ou mudou, e regras que valem depois dele | Playbook, `wiki/processes/` e `wiki/policies/`, no `/fechar-projeto` e no `/promover` |
| Notas e contexto pessoal do dono sobre o projeto | brain da pessoa, `wiki/projects/<slug>.md` |

O `slug` é o mesmo no tracker e no brain da pessoa. Prioridade só vive no tracker, e só
C-level ou admin muda. `kickoff` e `closing` são escritos por `tracker_create_project` e
`tracker_update_project`, sempre com o texto inteiro mostrado antes e o ok do dono. O projeto
não tem página no Playbook. Projetos antigos podem ter uma (`kickoff_ref`, ou
`wiki/projects/<slug>.md` no Playbook): é arquivo histórico, só leitura; com `kickoff` vazio,
ela é o kickoff do projeto (`company.md` → Decisões e projetos).

## Cadência

Todo projeto novo nasce **semanal, sexta 18:00**, no fuso do tracker. No kickoff o dono pode
mudar: `update_frequency` (`weekly`, `biweekly`, `monthly`), `update_weekday` (`seg`..`dom`),
`update_time` (`HH:MM`). Projeto que não precisa de update: `update_frequency: null`. Mudança
de cadência vale dali para a frente: ciclo antigo não vira atraso.

O tracker calcula o estado do ciclo na hora da leitura (`update_status.state` no projeto,
`project_updates_due` no digest do dono). Não existe pendência por ciclo, então **nunca abra
ação no tracker para lembrar de update**:

| `state` | O que significa | O que o agente faz |
|---|---|---|
| `ok` | update do ciclo feito | nada |
| `pending` | falta, mas ainda não é hora | nada |
| `due` | falta, e estamos na janela de lembrete (P1: 2 dias úteis antes do prazo, P2: 1, P3: no dia) | entra na fila e vira oferta de rascunho |
| `late` | o prazo passou sem update | topo da fila, como item vencido |
| `off` | sem cadência, ou projeto que não está `active` | nada |

Só o **dono** é cobrado. Membro pode postar o update, mas o lembrete não chega a ele.

## Montar o rascunho do update

O update não é um formulário para a pessoa preencher. O agente monta o rascunho com o que
aconteceu desde o último update, e o dono só confirma ou ajusta.

1. **Base**: `tracker_list_project_updates(slug, limit=3)`. O `next_focus` do último update é a
   régua: aconteceu ou não?
2. **O que aconteceu desde o último update** (só leitura):
   - `tracker_list_actions(project=<slug>, status=all)`: fechadas e abertas no período, as
     vencidas;
   - `tracker_list_decisions(project=<slug>, status=all)`: decididas e paradas;
   - `wiki/meetings/` e `wiki/daily/` do período que citam o projeto;
   - o `kickoff` do projeto (com ele vazio, a página antiga do Playbook, só leitura) e a página
     do projeto no brain da pessoa;
   - o tracker técnico, se o projeto tem um lá (estado e marcos, nunca a lista de tarefas);
   - o canal do projeto no chat, se o kickoff lista um.
3. **Rascunho**, curto, cada fato com a fonte (`armadilhas.md`, fato só com fonte):
   - **Farol**: `on_track` (dentro do prazo), `at_risk` (em risco), `blocked` (travado),
     `done` (concluído). `blocked` se algo para o projeto e depende de terceiro ou da
     liderança; `at_risk` se o término previsto escorregou, se o foco do último update não
     aconteceu ou se há ação sev1 ou sev2 vencida no projeto; `done` só se o dono disser que
     acabou; nos outros casos, `on_track`. Na dúvida entre dois, proponha o pior e diga por
     quê.
   - **O que mudou de material** (`summary`): 2 a 4 linhas. Entrega, número, decisão.
   - **Ajuda ou decisão da liderança** (`help_needed`): só o que precisa de alguém de cima.
     Vazio se nada.
   - **Foco até o próximo** (`next_focus`): 1 ou 2 linhas.
   - **Término previsto** (`target_end_at`): só se mudou.
4. **Mostre e espere o ok.** Sem fonte para algum campo, pergunte em vez de inventar. Mostre
   junto a linha que o ritual grava no brain da pessoa, se houver, para o mesmo ok valer para as duas.
5. **Postar**: `tracker_post_project_update(slug, farol, summary, help_needed?, next_focus?,
   target_end_at?, source="agent")`; se a pessoa escreveu o texto do zero, `source="manual"`.
   Para corrigir depois, poste outro: o histórico não se edita.
6. `farol: done`: não poste nem troque o status por aqui. Ofereça o `/fechar-projeto`, que
   posta o update final, grava o `closing` e encerra o projeto no tracker.
7. Pedido de ajuda com dono claro (alguém precisa decidir ou fazer algo): proponha também a
   ação ou a decisão no tracker, com `project=<slug>`, pelas regras de `tracker.md`: título
   curto, e no `context` o que trava e as opções.

**Eficácia:** a oferta de montar o update é `tracker_create_suggestion(kind="other",
rule="projeto:update", entity_type="project", entity_id=<id>)`. Se postou, `followed`.

## Report da reunião de projetos

Para quem conduz a reunião de projetos ou qualquer líder que quer a foto:
`tracker_project_report(max_priority?, since?)`. Ele traz cada projeto ativo com estado do
ciclo, último update, mudança de farol (`farol_changed`, `previous_farol`), término que mudou
(`end_moved`), os projetos com update faltando ou atrasado (`missing`, `late`) e os que pedem
ajuda (`help_needed`). Pelo conector o report não nomeia ninguém: sem dono, autor do update nem
ciclos perdidos.

Apresente nesta ordem: (1) pedidos de ajuda e decisões para a liderança; (2) faróis vermelhos
e amarelos, com o que mudou; (3) término que escorregou; (4) os projetos com update
faltando ou atrasado; (5) o resto em uma linha cada. Não reescreva os updates: cite e dê o link do
projeto (o `url` do projeto, quando for um endereço completo). Se a pessoa pedir, redija a
mensagem para o dono do projeto, que ela envia.
