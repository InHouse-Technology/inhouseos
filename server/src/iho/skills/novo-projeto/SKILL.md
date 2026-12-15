---
name: novo-projeto
description: Kickoff de um projeto novo (ou de um que já existe sem kickoff). Objetivo, problema, solução, metas, resultados esperados, riscos, datas e pessoas; cadência de update; o kickoff inteiro no projeto do tracker e a ligação das ações e decisões abertas do tema.
when: a pessoa diz "novo projeto", "kickoff", "abrir um projeto", ou digita /novo-projeto
aliases: kickoff, abrir-projeto
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /novo-projeto

Antes de ler pessoas ou conteúdo de conectores, siga a conferência de domínio e o
consentimento de `company.md`: mostre o workspace, compare com {{account_domains}} e espere
o ok. Domínio diferente ou não verificável bloqueia leitura e oferta de importação.
Fonte que este ritual não conseguiu ler (sem conector nesta sessão, ou domínio que bloqueia) é
dita numa linha curta no topo: “Não lido hoje: Gmail”. Sem instrução para conectar nem link, e sem
repetir dentro das seções; como conectar se responde quando a pessoa pergunta (`company.md`).

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`) (`projetos.md` diz onde
mora cada coisa) e o Compass (`compass.md`). O projeto mora no tracker: o kickoff inteiro vai
no campo `kickoff` do projeto, e nada é gravado no Playbook. Processo que o projeto criar sobe
para o Playbook no `/fechar-projeto`.

**Páginas antigas:** Playbooks de antes podem ter páginas de projeto em `wiki/projects/` (ou na
pasta que o `CLAUDE.md` do Playbook declara para projetos). São arquivo histórico: leia para
contexto, nunca grave nelas (`company.md` → Decisões e projetos).

## 1. Já existe?

- `tracker_list_projects`: slug ou nome parecido.
  - Existe com `kickoff` preenchido: diga isso, mostre o link e pare. Cadência, datas ou o
    próprio kickoff se corrigem com `tracker_update_project` (o kickoff inteiro, mostrado antes
    de gravar); se a pessoa quer ligar o que já está em andamento, vá ao passo 5.
  - Existe com `kickoff` vazio e uma página antiga do projeto no Playbook (a do `kickoff_ref`,
    ou `wiki/projects/<slug>.md`): leia a página (`brain_read(brain="company", path=...)`).
    O kickoff já foi feito lá; diga isso e ofereça trazê-lo para o campo `kickoff` (o texto da
    página, ajustado ao formato do passo 3, com o ok). A página fica como está.
  - Existe sem kickoff nenhum: é o kickoff de um projeto existente; siga e, no passo 4,
    atualize.

## 2. Kickoff

Monte o que já dá a partir do que a pessoa trouxe (documento, thread, reunião, conversa) e da
direção do período (`os_get_compass`: metas do período). Pergunte **numa mensagem só** o que
faltar, já com sua proposta preenchida para ela corrigir:

| Campo | Regra |
|---|---|
| Nome e `slug` | slug curto, `a-z0-9-`, o mesmo no tracker e no brain da pessoa |
| Dono | uma pessoa (e-mail em {{domain}}); padrão: quem chama |
| Membros | e-mails; não invente: se não sabe quem é, pergunte |
| Área responsável | a área de {{company}} que toca o projeto (`wiki/org.md` do Playbook) |
| Objetivo | 1 ou 2 linhas: o que muda quando o projeto acabar |
| Problema | o que dói hoje, com número e fonte quando houver; por que agora |
| Solução proposta | o caminho, em poucas linhas, e o que fica **fora de escopo** |
| Metas impactadas | as metas do período no Compass: **uma** meta primária oficial (a que o projeto mais move; as ações do projeto herdam esta) e as secundárias, se houver. Projeto habilitador diz qual meta destrava |
| Resultados esperados | pelo menos um **indicador** com fonte, valor de partida, meta e prazo: é a régua do `/fechar-projeto`. Valor de partida vem da fonte de dados que a empresa usa, com o link de onde veio. Sem indicador o kickoff não fecha: proponha um e pergunte |
| Riscos e dependências | o que pode impedir o resultado e de quem o projeto depende; vazio se nada |
| Início e término previsto | datas ISO |
| Cadência de update | **semanal, sexta 18:00** por padrão; só confirme. Outra: `biweekly`/`monthly`, dia `seg`..`dom`, hora `HH:MM`. Sem update: só se a pessoa pedir |
| Prioridade | só C-level ou admin define (o tracker recusa os outros). Para os demais o projeto nasce com a prioridade padrão, e a liderança decide: diga isso em uma linha |
| Links | projeto no tracker técnico, canal do chat, documentos |

Fato só com fonte: número sem fonte vira pergunta ou fica `(inferido)`. Nada sensível
(remuneração, saúde, 1:1) entra no kickoff: quem enxerga o projeto no tracker lê o kickoff.

## 3. Mostrar e esperar o ok

Mostre o kickoff inteiro, os campos do tracker (dono, membros, datas, cadência,
prioridade) e a página privada `wiki/projects/<slug>.md` do passo 6 como vai ser gravada.
Espere o ok: o mesmo ok cria o projeto no tracker e grava essa página.

O kickoff é markdown, nesta ordem (se o Playbook tem um processo de kickoff em
`wiki/processes/`, siga-o também e diga qual):

```markdown
Kickoff em AAAA-MM-DD, com <e-mails de quem participou>.

### Para que existe
<o objetivo>

### Problema
<o que dói hoje, com número e fonte; por que agora>

### Solução proposta
<o caminho>
Fora de escopo: <o que não entra>

### Metas impactadas
Primária: <meta>. Secundárias: <metas>.

### Resultados esperados
| Indicador | Partida | Meta | Prazo | Fonte |
|---|---|---|---|---|

### Pessoas
Dono: <e-mail>. Membros: <e-mails e papel>. Área: <área>.

### Riscos e dependências
- <risco ou dependência>

### Links
- <tracker técnico, canal do chat, documentos>
```

## 4. Tracker

Projeto novo: `tracker_create_project(slug, name, owner_email, members, kickoff, objective,
primary_goal, goals, expected_results, area, started_at, target_end_at, update_frequency, update_weekday,
update_time, priority?)`. `kickoff` é o texto do passo 3, inteiro; `objective`, `primary_goal`
(a meta primária), `goals` (as secundárias) e `expected_results` são o resumo estruturado que o
update, o report e o pacote leem. Não passe `kickoff_ref`: ele só existe como link de projetos
antigos. Já existia: `tracker_update_project` com os mesmos campos (um `kickoff_ref` antigo fica
como está). Leia `update_status.due_at` na resposta: é o primeiro prazo de update.

## 5. O que já está em andamento

Logo depois do passo 4, antes de criar ação ou decisão nova para o projeto. O update, o report
e o `/fechar-projeto` só enxergam o que tem `project=<slug>`, e é comum o kickoff chegar com
dezenas de ações do tema já abertas, sem projeto, espalhadas entre áreas.

1. **Candidatos** (só leitura): `tracker_list_actions(status=open)` e
   `tracker_list_decisions(status=open)`, filtrados por você:
   - **tema**: 3 a 6 termos e sinônimos tirados do nome, do problema e da solução do kickoff,
     no título e nas notas da ação, na pergunta da decisão. A varredura é sem `context`; peça
     `include_context=true` só para tirar a dúvida de poucos, com o filtro mais estreito
     (pessoa, status);
   - **pessoas**: dono e membros em `requester`/`waiting_on` (ação) ou `decider`/`requester`
     (decisão). Pessoa sozinha não basta: tem que bater com o tema também.
   O que já tem `project=<slug>` fica fora. O tracker devolve só o que quem chama enxerga: diga
   isso em uma linha, porque pode haver mais em outras áreas.
2. **Mostrar ao dono**, em dois grupos: **sem projeto** e **em outro projeto** (com o nome do
   projeto). Cada linha: id e título, quem espera quem, há quantos dias e por que entrou
   (termo ou pessoa). Marque como proposta os de ligação clara; os duvidosos vão separados.
   Mais de 20: agrupe por área ou subtema e peça o ok por grupo. Nenhum: uma linha.
3. **Ligar com o ok**: `tracker_update_action(action_id, project=<slug>)` e
   `tracker_update_decision(decision_id, project=<slug>)`, só esse campo; nunca feche e recrie.
   - **Em outro projeto**: só muda com o ok do dono daquele projeto (`tracker_list_projects`).
     Redija a mensagem para a pessoa enviar e só grave quando ela disser que o outro dono
     concordou.
   - **Sem permissão**: não insista. Liste no fim quem pode ligar (quem pediu ou quem deve) e
     ofereça redigir o pedido.
4. Só depois, se o kickoff pediu algo que não existe no tracker, proponha a ação ou a decisão
   nova com `project=<slug>`, pelas regras de `tracker.md`: título curto e, no `context`, o
   trecho do kickoff que a pede (citado, não colado) e o porquê.

## 6. Brain da pessoa e fechamento

- `wiki/projects/<slug>.md` (privado): o projeto no tracker (slug e link), o papel da pessoa e
  as notas e o contexto pessoal dela, que não vão para o tracker. `sources` com a origem.
  Mostrada no passo 3 com o kickoff e gravada com o ok dele: página fora do `autosave`, então espera o ok da pessoa (`brain.md` → Anotações automáticas).
- `wiki/log.md`: `## [AAAA-MM-DD] novo-projeto | <slug>: kickoff no tracker, update
  <frequência> até <dia> <hora>, N ações e N decisões ligadas`, por `brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim).
- Responda em 3 linhas: o projeto no tracker (o `url`, se vier completo), o primeiro prazo de
  update e o que foi ligado no passo 5.
- Pasta no disco: o backup do fim de `brain.md`.
