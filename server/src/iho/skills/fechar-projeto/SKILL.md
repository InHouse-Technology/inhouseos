---
name: fechar-projeto
description: Fechamento oficial de um projeto, o par do /novo-projeto. Veredito sobre o problema do kickoff, entregas frente à solução, resultados dos indicadores (e remedição do que ainda não dá para medir), processos e regras que ficam, destino das pendências, materiais; grava o fechamento no projeto do tracker, sobe para o Playbook os processos criados e encerra o projeto.
when: a pessoa diz "fechar projeto", "encerrar projeto", "fechamento do projeto", "o projeto acabou", ou digita /fechar-projeto
aliases: encerrar-projeto, fechamento-do-projeto
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /fechar-projeto

Antes de ler pessoas ou conteúdo de conectores, siga a conferência de domínio e o
consentimento de `company.md`: mostre o workspace, compare com {{account_domains}} e espere
o ok. Domínio diferente ou não verificável bloqueia leitura e oferta de importação.
Fonte que este ritual não conseguiu ler (sem conector nesta sessão, ou domínio que bloqueia) é
dita numa linha curta no topo: “Não lido hoje: Gmail”. Sem instrução para conectar nem link, e sem
repetir dentro das seções; como conectar se responde quando a pessoa pergunta (`company.md`).

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`). O fechamento vai no
campo `closing` do projeto no tracker (`projetos.md`), não no Playbook. Para o Playbook sobem
só os processos que o projeto criou ou mudou, pelos passos 2 a 4 do `/promover`
(`os_get_skill(name="promover")`), e as regras que saíram de decisões do projeto, pelo
**Decisão tomada** do `/promover`, com o consentimento de quem decidiu. Se o Playbook tem um
processo de fechamento de projeto em `wiki/processes/`, siga-o também e diga qual.

**Layout da empresa:** os caminhos do Playbook citados aqui são o padrão. Se o Playbook
tem `CLAUDE.md` na raiz, as pastas, modelos, índice, log e tipos de página de lá
mandam; as regras do que pode subir, do consentimento e do sensível continuam valendo.
Páginas antigas de projeto (`wiki/projects/` ou a pasta que o `CLAUDE.md` do Playbook declara)
são arquivo histórico: leia, nunca grave nelas (`company.md` → Decisões e projetos).

Princípio: **o projeto existiu para resolver um problema, não para cumprir a solução
proposta.** O fechamento responde primeiro se o problema foi resolvido; as entregas vêm
depois, como evidência. O que o projeto deixou (processos, materiais, indicadores) precisa ficar
achável por qualquer pessoa, e pelo agente dela, muito depois do fim.

Quem confirma é o **dono** do projeto. Se quem roda não é o dono, monte tudo e o texto final vai
para o dono validar antes de gravar; redija a mensagem, não envie.

## 1. Qual projeto e o que já existe

- `tracker_list_projects`: ache o slug (a pessoa disse o nome, ou liste os `active` de que ela é
  dona e pergunte qual). Leia o projeto inteiro, com `kickoff` e `closing`.
  - `closing` preenchido: o projeto já foi fechado. Diga isso, mostre o link e pare. Corrigir o
    fechamento é `tracker_update_project(slug, closing=<texto inteiro>)`, mostrado antes de
    gravar.
  - Projeto `done` sem `closing`: fechamento retroativo; siga. No passo 9 o status já está
    `done`.
  - `kickoff` vazio: procure a página antiga do projeto no Playbook (a do `kickoff_ref`, ou
    `brain_read(brain="company", path="wiki/projects/<slug>.md")`), só leitura. Ela tem o
    kickoff: use-o como o kickoff do projeto (e um `## Fechamento` já preenchido lá também
    conta como projeto fechado). Não tem: diga que o projeto não tem kickoff registrado e
    monte o problema e a solução com o dono a partir das fontes antes de seguir; no passo 9
    esse kickoff vai para o campo `kickoff`, marcado "reconstruído no fechamento, em DATA".
- Histórico, só leitura: `tracker_list_project_updates(slug, limit=200)`;
  `tracker_list_actions(project=<slug>, status=all)`; `tracker_list_decisions(project=<slug>,
  status=all)`; `wiki/projects/<slug>.md`, `wiki/meetings/` e `wiki/daily/` do brain da pessoa
  que citam o projeto; os links do kickoff (documentos, tracker técnico, canal do chat).

## 2. O problema foi resolvido?

Monte com o que leu e pergunte ao dono **numa mensagem só** o que faltar, já com sua proposta
preenchida para ele corrigir:

- **Problema do kickoff**: uma ou duas linhas, como foi escrito (com o número, se havia).
- **Situação de hoje**: o mesmo problema agora, com evidência e fonte; número antes e depois
  quando houver. Sem fonte, pergunte; não deduza que resolveu porque as entregas saíram.
- **O que foi entregue**: 3 a 6 blocos frente à `Solução proposta`, uma ou duas linhas cada.
  Desvio relevante vem com uma linha de por quê.
- **Veredito**: `resolvido`, `parcialmente resolvido` ou `não resolvido`. Resolvido só com
  evidência de que a dor do kickoff deixou de existir ou caiu ao nível esperado; entregas sem
  evidência de efeito = parcialmente. Na dúvida, proponha o pior e diga por quê.
- **O que falta para resolver** (parcial ou não resolvido): o que sobra e para onde vai
  (passo 5).

## 3. Resultados

Para cada resultado esperado do kickoff (e do `expected_results` do projeto no tracker):

| Indicador | Partida | Meta | Medido | Fonte | Data da medição | Remedir em |
|---|---|---|---|---|---|---|

- **Medido agora**: da fonte de dados que a empresa usa ou da que o dono indicar; cada número
  com o link de onde veio.
- **Projeto sem métrica de sucesso**: defina com o dono agora (indicador, fonte, partida e
  meta) e registre no fechamento: "métrica definida no fechamento, em DATA". Não julgue o dono.
- **Ainda não dá para medir** (efeito que demora): combine com o dono quando remedir (30, 60 ou
  90 dias) e quem mede depois do fim (padrão: o dono do processo resultante, senão o dono do
  projeto). No passo 9 isso vira ação no tracker com prazo.

## 4. Legado: processos e regras

- **Processos**: o que o projeto criou ou mudou na forma de trabalhar. Cada um vira (ou
  atualiza) uma página em `wiki/processes/<slug>.md` do Playbook:
  - **nome pelo assunto, não pelo projeto**: o processo continua depois que o projeto acaba;
  - **dono do processo** daqui para frente (pergunte; não presuma que é o dono do projeto);
  - `## Relacionado` com o projeto no tracker (slug e link) e o link do material de origem;
  - passos resumidos; o detalhe fica no material linkado. Evidência por afirmação vale
    (`brain.md`): duas fontes independentes, senão `(a confirmar)`.
  Antes de criar, confira o `wiki/index.md` do Playbook: se já existe página do assunto,
  atualize.
- **Regras**: das decisões do projeto no tracker, as que mudam uma regra que vale para a
  empresa depois do fim do projeto: ofereça o **Decisão tomada** do `/promover`, que põe a regra
  na página do processo ou da política, com o `D-NNNN` e o consentimento de quem decidiu (se não
  é a pessoa, redija o pedido). As que só valiam dentro do projeto ficam no tracker; nada a
  fazer.

## 5. Pendências

Cada ação aberta com `project=<slug>` precisa de um destino, proposto por você e confirmado pelo
dono:

- **fechar** (`tracker_close_action` com `evidence` e `expect_title_contains`), se está feita
  (`done`, com a evidência) ou perdeu sentido com o fim do projeto (`wontfix` com `reason=perdeu_sentido`, dizendo por quê);
- **passar** para outra pessoa (`tracker_update_action` com `waiting_on_email`);
- **levar** para outro projeto ou para o dono do processo (`tracker_update_action` com
  `project` ou `waiting_on_email`).

Nunca feche e recrie (`tracker.md`). O que falta para resolver o problema e não é ação aberta:
vira ação nova, item de outro projeto, sugestão de projeto novo (`/novo-projeto`) ou fica
registrado como descartado, com o motivo.

## 6. Aprendizados

Três a cinco linhas: o que repetir e o que evitar no próximo projeto. Fato, não julgamento de
pessoa. Nada sensível: quem enxerga o projeto no tracker lê o fechamento.

## 7. Material para humanos

O fechamento no tracker é o registro para os agentes. Para as pessoas:

1. **Pergunte pelos materiais que já existem**: apresentação final, documentos, pasta,
   dashboards. Guarde cada link; a apresentação vai no topo do fechamento.
2. **Se nenhum material consolida o projeto**, ofereça gerar um documento pelo conector de
   documentos da pessoa, na pasta que o dono indicar. Conteúdo: o do fechamento, em
   linguagem para quem não acompanhou, mais um índice dos processos com link. Crie só no
   passo 9, com o ok.

## 8. Mostrar tudo e esperar o ok

Mostre numa mensagem: o fechamento inteiro, as páginas de processo novas ou o diff das
existentes, o update final, as mudanças no tracker (status, destino de cada ação, ações de
remedição, o kickoff reconstruído, se houver) e o que vai para o brain da pessoa. O que sobe
não desce: espere o ok do dono.

O fechamento é markdown, no campo `closing` do projeto:

```markdown
Fechado em AAAA-MM-DD por <e-mail do dono>.
Material: [Apresentação final](link) · [Documento consolidado](link) · [Pasta](link)

### O problema foi resolvido?
**Veredito: parcialmente resolvido.**
Problema do kickoff: <uma linha>. Hoje: <situação, com número e fonte>.

### O que foi entregue
- **<Bloco>:** <uma ou duas linhas> ([material](link))
- Desvios: <o que mudou frente à solução proposta e por quê>

### Resultados
| Indicador | Partida | Meta | Medido | Fonte | Data | Remedir em |
|---|---|---|---|---|---|---|

### Legado
- Processos: wiki/processes/<slug>.md — dono <e-mail>
- Regras: <regra, em uma linha> em wiki/<processes|policies>/<slug>.md ([D-NNNN](link))

### O que ficou para depois
- <item> → <destino: OL-NNNN de <e-mail> | projeto <slug> | descartado: motivo>

### Aprendizados
- <linha>
```

Fato só com fonte em tudo. Uma página antiga do projeto no Playbook não é tocada: o
fechamento vive no tracker.

## 9. Gravar

Com o ok, nesta ordem:

1. **Playbook**, se o projeto deixou processos (passo 4 do `/promover`, um commit só, relendo
   antes): páginas de processo e `wiki/index.md` (processos novos), mensagem
   `processo: legado de <slug>`. Sem permissão de escrita: entregue as páginas prontas a um
   admin, siga com o tracker e diga em uma linha o que falta.
2. **Tracker**:
   - `tracker_post_project_update(slug, farol="done", summary=<veredito e 2 ou 3 linhas do que
     foi entregue e do resultado>, next_focus=<remedições agendadas, se houver>,
     source="agent")`. Fechamento retroativo que já tem update `done`: não poste outro;
   - `tracker_update_project(slug, closing=<o fechamento inteiro>, status="done")` (sem
     `status` se já está `done`), mais `kickoff=<o kickoff reconstruído>` quando houver;
   - o destino de cada ação aberta (passo 5);
   - cada remedição: `tracker_create_action(type="loop", project=<slug>,
     waiting_on_email=<quem mede>, requester_email=<dono do projeto>, sev=3, due_at=<data>,
     title="Remedir <indicador> do projeto <slug> e registrar no fechamento", context=<a meta
     do kickoff, como medir e por que ainda não dava para medir>)`. Quem remede
     registra o número com `tracker_update_project(slug, closing=...)`, sobre o texto relido.
3. **Regras aceitas**: o **Decisão tomada** do `/promover`, uma por vez. Regra que ainda espera
   o sim de quem decidiu fica no Legado como `(aguardando <e-mail>)`.
4. **Documento consolidado** (se o dono pediu): crie, ponha o link no topo do fechamento e grave
   de novo (`tracker_update_project(slug, closing=...)`, sobre o texto relido).
5. **Brain da pessoa**: `wiki/projects/<slug>.md` com `status: concluído`, o veredito e os
   caminhos, com o ok do fechamento (página fora do `autosave`, então espera o ok da pessoa (`brain.md` → Anotações automáticas)); `wiki/log.md`:
   `## [AAAA-MM-DD] fechar-projeto | <slug>: <veredito>, N processos no Playbook, N
   remedições`, por `brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim).
6. Responda em até 4 linhas: o projeto no tracker (o `url`, se vier completo), os processos no
   Playbook, o veredito e as datas de remedição. Pasta no disco: o backup do fim de
   `brain.md`.

## Projeto cancelado ou interrompido

Mesmo fluxo. O veredito reflete o problema (em geral `não resolvido`), o fechamento diz por que
parou (com fonte) e o que foi entregue até ali também vira legado, se tiver valor. No tracker,
`status="done"` com o motivo no update final: o tracker não tem status de cancelado; não
invente status.
