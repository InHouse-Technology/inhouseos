---
name: processos
description: Compara o que acontece com o que os processos do Playbook dizem. Lê o relatório por processo do tracker e as páginas dos processos, aponta gargalos (passo acima do prazo, pendências acumuladas numa pessoa, cobrança demais), desvios que se repetem, processos sem uso e processos que faltam (pendências recorrentes sem processo), e propõe o caminho de cada um: rascunho de processo, mudança na página ou projeto. Só propõe; nada é gravado sem o ok.
when: a pessoa pede para revisar os processos, achar gargalos, ver "onde a gente trava", comparar o que fazemos com o Playbook, propor projetos a partir dos processos, ou digita /processos
aliases: gargalos, revisar-processos
docs: brain.md, company.md, tracker.md, projetos.md, armadilhas.md
---

# /processos

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um,
`os_get_skill` com `doc`). Este ritual lê e propõe: nenhuma página, ação, sugestão ou projeto
é gravado sem o ok explícito da pessoa, item por item.

## 1. Recorte

`iho_whoami` diz quem pede. A janela padrão é de 90 dias; a pessoa pode pedir outra ou um
processo só. O relatório vê o que a pessoa vê no tracker: ela mesma, o time de quem lidera,
todo mundo para C-level e admins. Diga o recorte (`scope`) na primeira linha da resposta.

## 2. Números

`tracker_process_report(days, process)`. Se `playbook_checked` vier `false`, o servidor não lê
os processos do Playbook: diga isso e siga só com os números.

Se nenhum processo tem ações ligadas (`processes` vazio), a ligação ainda não começou: diga
isso em uma linha, vá direto para os processos que faltam (passo 4) e ofereça ligar o que
está solto (passo 6).

## 3. Páginas

Para cada processo do relatório com ações, leia `wiki/processes/<slug>.md` do Playbook com
`brain_read(brain="company")`: os **Passos** (a numeração é a do `#passo`), prazos e SLAs, o
**dono** (`owner`), as **Regras** e os **Sinais de que não está sendo seguido**. Dos processos
em `playbook_without_actions`, basta o nome e o dono. Nunca invente um prazo que a página não
tem: sem prazo escrito, compare com os outros passos e diga que a página não define prazo.

## 4. Comparar

Cada achado traz o número do relatório e o trecho da página que ele contraria. Amostra com
menos de 5 ações num processo ou passo é indicativa: mostre, mas não proponha projeto em cima
dela.

- **Passo lento**: `median_days_to_close` de um passo acima do prazo da página, ou `overdue_now`
  alto frente ao `open_now`.
- **Pendências concentradas**: em `waiting_on`, poucas pessoas (`people`) para muitas abertas
  do passo, ou várias com vencidas (`with_overdue`). É capacidade ou ponto único de falha, não
  culpa: o relatório não dá nomes, e a conclusão também não.
- **Cobrança demais**: `chases_per_done` de 2 ou mais. O passo anda à base de cobrança; quase
  sempre o gatilho ou o dono do passo não está claro na página.
- **Desistências**: `gave_up` relevante frente ao `done`.
- **Desvio que se repete**: `deviations` de 2 ou mais. O processo diz uma coisa e as pessoas
  fazem outra: ou a regra está errada, ou ninguém a conhece.
- **Processo sem uso**: em `playbook_without_actions`. Pode ser só falta de ligação, ou o
  processo envelheceu: não conclua, pergunte ao dono.
- **Processo que falta**: em `unlinked`, agrupe os títulos de exemplo de cada área pelo que
  pedem (o mesmo verbo e objeto, a mesma contraparte). Três ou mais na janela é um processo
  que existe na prática e ninguém escreveu. Dê um nome pelo assunto, não pela pessoa.

Escolha os achados mais fortes, no máximo 5, pelo tamanho do efeito (vencidas e dias acima
do prazo primeiro). O resto entra numa linha.

## 5. Propor o caminho

Cite as ações no formato de `tracker.md` → Item citado leva título, inclusive nos rascunhos.
Para cada achado, um caminho só, o menor que resolve:

- **Ajuste na página** (prazo que falta, passo confuso, dono do passo, regra): rascunhe a
  mudança e mostre o diff. Quem publica é o dono do processo, pelo `/promover`. Regra nova que
  sai de uma decisão segue `company.md` (a decisão no tracker primeiro).
- **Processo que falta**: rascunhe a página no modelo do Playbook (`_templates/processo.md`,
  se existir), com `status: rascunho`, os passos inferidos dos exemplos (cite as OLs) e o dono
  a confirmar. Publicação só pelo `/promover`, com o ok de quem vai ser dono.
- **Projeto**: quando resolver exige trabalho além da página (sistema, outra área, gente,
  contrato). Monte o rascunho do kickoff para o `/novo-projeto`: o problema com os números e
  as OLs citadas, as metas do Compass que ele afeta, a solução como hipótese e o dono sugerido
  (o dono do processo). Só abra com o ok, pelo `/novo-projeto`.
- **Avisar o dono**: se quem pede não é o dono do processo, ofereça uma OL para o dono
  (`tracker_create_action` com `process=<slug>` e os números em `context`).

Cada caminho que a pessoa aceitar mostrar vira sugestão:
`tracker_create_suggestion(kind=promote, rule="processos:<slug>")` para página e processo
novo, `kind=other` para projeto, com `entity_type=action` e `entity_id` quando houver uma OL.

## 6. Ligar o que está solto

Ofereça, com o ok: das ações abertas sem processo (`tracker_list_actions(process=none)`), as
que claramente são etapa de um processo em uso. Mostre a lista
(`[OL-0123](url) "homologar fornecedor" → compras#2`) e, com
o sim, `tracker_update_action(action_id, process=...)` em cada uma. No máximo 20 por vez; na
dúvida, deixe solta.

## 7. Resposta

**Processos — últimos <N> dias, <recorte>**

Uma linha: quantas ações ligadas a quantos processos, quantas sem processo.

**Achados**: um bloco por achado, com o número, o trecho da página e o caminho proposto.

**Processos que faltam**: nome sugerido, área, quantas OLs, duas ou três ações de exemplo no mesmo formato.

**Próximo passo**: as escolhas, uma por linha, para a pessoa dizer qual quer agora.

Nunca: ranking de pessoas, conteúdo sensível, prazo que a página não tem, gravar sem o ok.
