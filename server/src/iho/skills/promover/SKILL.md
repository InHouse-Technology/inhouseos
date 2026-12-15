---
name: promover
description: Promove um item do brain da pessoa para o Playbook (conhecimento compartilhado de {{company}}): processo, política, a regra que saiu de uma decisão tomada, rito ou dono de algo. Decisão vira regra na página do processo ou da política, com o registro no tracker como o porquê; direção vai para quem publica o Compass; o que é temporário fica no tracker. Pede consentimento de quem decidiu e nunca sobe conteúdo sensível.
when: a pessoa diz "promove", "sobe para o Playbook", "promove para o Playbook", "isso é da empresa" (ou ainda "sobe para o Handbook" / "sobe para o brain da empresa"), ou digita /promover; ou outra skill achou decisão ou processo que vale para todos
aliases: promove, promover-para-empresa
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /promover

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

O que sobe deixa de ser da pessoa e passa a ser de {{company}}: todo membro ativo lê o Playbook.
Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`) e o
`BRAIN.md` do brain da pessoa. Nada sobe sem o ok dela; o que sobe não desce.

**Layout da empresa:** os caminhos do Playbook citados aqui são o padrão. Se o Playbook
tem `CLAUDE.md` na raiz, as pastas, modelos, índice, log e tipos de página de lá
mandam; as regras do que pode subir, do consentimento e do sensível continuam valendo.
Pastas de decisões e de projetos (`wiki/decisions/`, `wiki/projects/` ou as que o
`CLAUDE.md` do Playbook declara) são arquivo histórico: leia, nunca grave nelas
(`company.md` → Decisões e projetos).

## 1. O que vai subir e se pode

Identifique o item: página, seção ou trecho que a pessoa apontou, ou o que a skill que chamou
identificou. Classifique e aplique a regra:

| Tipo | Regra | Onde, no Playbook |
|---|---|---|
| Processo novo ou alterado | sobe sempre; precisa de dono (`owner`) | `wiki/processes/<slug>.md` |
| Política nova ou alterada (o que pode e o que não pode, quem aprova o quê) | sobe sempre; precisa de dono | `wiki/policies/<slug>.md` |
| Decisão tomada | siga **Decisão tomada**, abaixo: ela vira regra no Playbook, sugestão para o Compass ou fica no tracker | depende do tipo |
| Dono de processo, política ou sistema | sobe sempre, no `owner` da página do que ele é dono | a página do item |
| Rito da empresa (reunião recorrente): objetivo, cadência, dono, participantes, decisão que produz | sobe sempre | `wiki/rituals/<slug>.md` |
| Projeto: kickoff, dono, pessoas, estado, fechamento | não é daqui: vive no tracker (`/novo-projeto`, `/atualizar-projeto`, `/fechar-projeto`). Processo que o projeto criou sobe como processo | — |
| Conteúdo de reunião, thread, e-mail | nunca em bruto; só a síntese que virou um dos tipos acima | — |
| Página ou item `sensitive: true` (1:1, RH, remuneração, saúde, vida pessoal) | **nunca**. Diga isso e pare | — |
| Ação ou pendência | não é daqui: já vive no tracker | — |
| Organograma, políticas do setup (`wiki/policies/connectors.md`, `wiki/policies/privacy-exit.md`), Compass, `settings.json`, `skills/` | não é daqui: só admin muda, pelo setup-os, pelo `/compass` ou à mão | — |

### Decisão tomada

A decisão é um registro do tracker (quem decidiu, quando, desfecho, visibilidade), não uma
página do Playbook. O Playbook guarda só a regra que saiu dela, dentro do processo ou da
política a que pertence; quem lê o processo vê a regra de hoje, e o `D-NNNN` diz o porquê e
desde quando. Nunca crie página de decisão.

1. **Registro no tracker.** Ache a decisão (`tracker_list_decisions`, pela pergunta, por quem
   decidiu e pelo projeto). Aberta: proponha `tracker_decide(decision_id, outcome,
   expect_question_contains)` com o desfecho e a evidência. Não existe: proponha
   `tracker_create_decision` (pergunta curta, `context` com o porquê e onde ela foi tomada,
   `decider_email`, `visibility`, `project` se for de um projeto) e o `tracker_decide` logo depois. Grave com o ok da pessoa, pelas regras de
   `tracker.md`; guarde o `D-NNNN` e o link dele.
2. **O que ela muda.** Proponha o tipo e pergunte à pessoa **numa mensagem só** (pode ser mais
   de um):
   - **Muda uma regra que vale daqui para a frente** (como se faz um processo, o que uma
     política permite, quem aprova o quê): vai para o Playbook como regra (item 3).
   - **Dá a direção do período** (foco, meta, o que fica de fora): é do Compass, e só quem
     publica o Compass escreve nele. Não grave no Playbook nem no Compass. Se a pessoa pode
     publicar (`iho_whoami.compass_editor`), ofereça o `/compass`; senão, redija a mensagem
     para quem publica (C-level ou quem o Compass nomeia), que a pessoa envia. Marque o
     destino (passo 5) e pare.
   - **Temporária ou só vale dentro de um projeto** (ex.: "produto X grátis em novembro"):
     fica no tracker, com `project=<slug>` quando é de um projeto. Nada sobe: marque o
     destino (passo 5) e pare.
3. **Regra no Playbook.** **Pergunte a quem decidiu** se a regra pode ir para o Playbook e
   espere o sim. Se quem decidiu não é a pessoa, ela pede; o agente redige o pedido, não
   envia. Com o sim, siga os passos 2 a 5 com a página do processo, da política ou do rito a
   que a regra pertence; nenhuma serve: proponha uma política nova em `wiki/policies/<slug>.md`.

Se quem decidiu disser **não**: `tracker_record_event(entity_type=decision, entity_id=<id>,
kind=decision_not_shared)` sem conteúdo, e pare; uma linha sobre isso no `wiki/log.md` segue
`brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim). Se a decisão veio de
uma sugestão do agente, registre `tracker_suggestion_outcome(ignored)`.

## 2. O que já existe

Leia o `wiki/index.md` do Playbook (`brain_read(brain="company", path="wiki/index.md")`)
e procure página do mesmo assunto (`brain_search(brain="company", query=<tema>)`). Se o Playbook
tem modelos para o tipo (ex.: `wiki/processes/_modelo.md`), use-os. Já existe página
do assunto: você **atualiza** essa página, não cria outra; texto antigo fica `~~riscado~~` com
`supersedes:` (`brain.md` → Versões de páginas na busca), menos na seção `## Regras`, onde a
linha da regra é trocada (o git guarda o histórico). Guarde o `head` do
`brain_status(brain="company")`: é o `base_head` do passo 4.

## 3. Escrever e mostrar

Redija a página nova ou o diff da existente. Fato, sem opinião, sem trecho bruto de fonte.
**Evidência por afirmação** (`brain.md`): em processo e tema, duas fontes independentes por
afirmação, senão `(a confirmar)`; o que é dedução fica `(inferido)` ou vira pergunta em aberto.
Fonte compartilhável: link que os membros abrem, ou "segundo <e-mail>, em DATA" quando a fonte
é a memória da pessoa. Nunca cite como fonte uma página do brain privado: o leitor não a
alcança. Uma página errada no Playbook contamina o agente de todo mundo.

Frontmatter: `title`, `owner`, `created`, `updated`, `sources`, `status`.

**Regra de uma decisão**: uma linha na seção `## Regras` da página (crie a seção, logo depois
do resumo, se não existe), escrita como a regra vale hoje, no presente, e o porquê no fim:

```markdown
## Regras
- Reembolso acima de R$ 500 precisa do ok de finanças antes de sair. Desde 2026-11-03,
  [D-0042](<link>) (decidida por <e-mail>).
```

Regra que substitui outra: troque a linha antiga pela nova, com a decisão nova; não deixe as
duas, nem a antiga riscada. Se o resto da página contradiz a regra (um passo do processo, um
exemplo), corrija também e mostre o diff.

**Mostre a página inteira e espere o ok.**

## 4. Publicar

Releia a página que vai atualizar logo antes de gravar (`armadilhas.md`).

1. `brain_push(brain="company", files=[{path, content}, {path: "wiki/index.md", content}],
   message="<tipo>: <resumo>", base_head=<head do passo 2>)`, um commit só com a página e o
   índice atualizado na seção certa (página existente sem página nova: o índice não muda).
   `<tipo>`: `processo`, `politica`, `regra` (com o `D-NNNN` no resumo), `rito`.
   Página existente: o arquivo inteiro, montado sobre o texto que você acabou de ler, nunca
   reescrito de memória.
2. Erros:
   - `conflict: true`: alguém gravou antes; nada foi escrito. Releia, refaça a edição sobre o
     texto novo e grave com o head novo. Nunca suba por cima nem retire `base_head`.
   - `admin_only` ou `forbidden_path`: a pessoa não escreve nesse caminho do Playbook.
     Diga isso em uma linha, entregue a página pronta e diga quem pode publicar: um admin, ou
     quem um admin deixou escrever no Playbook (`brain_grant`). Não tente outro caminho.
3. Confira por leitura (`brain_read(brain="company", path=...)`) e reporte o commit em uma
   linha.

## 5. Fechar no brain da pessoa

1. Na página de origem: frontmatter `promoted: company/<caminho>` e `updated: hoje`; no corpo,
   o caminho da página no Playbook. Decisão: na linha dela em `## Decisões`, o destino, para o
   `/lint` não propor de novo: `_destino: regra em company/<caminho>_`, `_destino: Compass,
   sugerida a <e-mail> em DATA_` ou `_destino: tracker, D-NNNN_`.
2. Se veio de sugestão do agente: `tracker_suggestion_outcome(followed)`.
3. `wiki/log.md`: `## [AAAA-MM-DD] promover | <slug> → company/<caminho>`, por `brain.md` → Anotações automáticas (com `autosave` `true`, grave e diga; sem ele, mostre e grave com um sim).
4. Pasta no disco: o backup do fim de `brain.md`.
