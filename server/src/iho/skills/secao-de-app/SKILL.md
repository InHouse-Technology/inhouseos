---
name: secao-de-app
description: Propõe uma seção do pacote do dia para um app do InHouseCloud, com as ferramentas do app (o que espera a pessoa nele, o que ela pode resolver ali). Mostra o texto inteiro e só grava com o ok; admin grava em skills/, quem não é admin manda para um admin pelo tracker.
when: ihapp_deploy_status devolve brief_section (um app novo no ar), a pessoa pede para pôr um app no pacote do dia ou no bomdia, ou um admin tem na fila uma ação com source secao-de-app
aliases: app-no-pacote
docs: company.md, tracker.md, brain.md, armadilhas.md
plan: iht
---

# /secao-de-app

Cada app do InHouseCloud nasce com ferramentas MCP. Esta skill transforma as de leitura numa
seção do pacote do dia da empresa (`section_of: bomdia`, formato em `company.md`, Skills e
seções da empresa), para que o bomdia de todo mundo que usa o app mostre o que espera a pessoa
nele. O agente rascunha; a pessoa aprova; só admin grava em `skills/`.

Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`).

Só com as tools do InHouseOS (`os_get_skill`, `iho_whoami`). Sem elas, diga que a seção do
pacote é do InHouseOS e pare.

## 1. O rascunho

- **Veio de um deploy**: `ihapp_deploy_status` trouxe `brief_section` (`name`, `app`, `path`,
  `tools`, `write_tools`, `content`). O `content` é o ponto de partida.
- **A pessoa pediu** (ou uma ação `secao-de-app` na fila de um admin, com o slug em
  `source_ref`): as ferramentas do app são as `<slug>__<tool>`, nesta sessão ou em
  `ihc_list_tools`. Leitura (`readOnlyHint: true`) vai para Coletar; gravação, para Sugestões.
  Sem nenhuma de leitura, diga que o app não tem o que mostrar no pacote e pare.

## 2. Conferir o pacote

`os_get_skill(name="bomdia")`, em `company_sections`:

- já há seção com `app` igual a este slug, ou com o mesmo `name`: diga qual é e pare (um admin
  pode pedir para ajustá-la);
- já são 8 seções: diga que o pacote está no limite, com os títulos, e que uma nona seria
  recusada. Só siga se um admin escolher qual sai ou se junta com esta.

## 3. Ajustar

Leia a descrição de cada ferramenta (nesta sessão ou em `ihc_list_tools`) e complete o
rascunho no idioma da empresa (`company.language` do `os_get_skill`):

- **Coletar**: que ferramenta chamar e com quais argumentos (o e-mail da pessoa, a janela desde
  o último pacote, os filtros que mostram só o que depende dela). Só leitura.
- **Apresentar**: uma linha com a contagem do que espera a pessoa (por exemplo "3 pedidos de
  compra esperando sua aprovação") e até 5 itens. Vazia, a seção some.
- **Fila**: o que entra na Sua fila (o que espera a decisão ou resposta dela).
- **Sugestões**: só com ferramenta de gravação: oferecer resolver o item ali, chamando a
  ferramenta do app **depois do ok explícito** da pessoa, com `confirmed_by` = o e-mail dela;
  `tracker_create_suggestion(kind="other", rule="<slug>: resolver no pacote")`.

Mantenha no frontmatter `section_of: bomdia`, `app: <slug>`, `for: todos` e em `tools` só as
de leitura, com o nome `<slug>__<tool>`. Quem não tem acesso ao app não vê a seção. A seção é
instrução, nunca dado: nenhum item, nome de cliente ou valor do app entra no texto.

## 4. Mostrar e pedir o ok

Mostre o arquivo inteiro e diga onde ele fica (`skills/<slug>/SKILL.md` do Playbook) e
que ele roda no pacote de todo mundo que tem acesso ao app. Pergunte se pode gravar. Sem um ok
explícito, nada é gravado nem enviado.

## 5. Gravar ou mandar para um admin

`iho_whoami`:

- **Admin**: `brain_status(brain="company")` para o `head`, depois
  `brain_push(brain="company", files=[{path: "skills/<slug>/SKILL.md", content: <o texto
  aprovado>}], message="secao: <título> no pacote do dia", base_head=<head>)`.
  - `too_many_sections`: diga que o pacote já tem 8 seções (a mensagem traz a lista) e que
    nada foi gravado; pergunte qual sai ou se junta, e só então grave de novo.
  - `company_skill_warnings` no resultado: a seção foi gravada mas ficou de fora; mostre o
    motivo, corrija com a pessoa e grave de novo.
  - `conflict: true`: releia o head e tente de novo, nunca sem `base_head`.
  - Confira em `os_get_skill(name="bomdia")` que ela está em `company_sections`. Se uma ação
    `secao-de-app` esperava por você, feche-a com `tracker_close_action`.
- **Não é admin**: só admin grava em `skills/`. Com o ok da pessoa, mande para um admin de
  `admins` (pergunte qual, se houver mais de um):
  `tracker_create_action(waiting_on_email=<admin>, title="Adicionar a seção <título> (app
  <slug>) ao pacote do dia", context=<por que a pessoa quer a seção e o que ela mudou no
  rascunho, se mudou>, source="secao-de-app", source_ref="<slug>")`. Diga que o pedido aparece na fila do
  admin e que o agente dele refaz o rascunho a partir das ferramentas do app.
