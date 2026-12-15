---
name: lint
description: Revisa a saúde do brain, a evidência por afirmação, pendências, promoção, coerência, páginas órfãs e supersessão. Só propõe mudanças.
when: a pessoa pede revisão de saúde do brain, checagem de fontes, ou digita /lint
aliases: revisar-brain
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /lint

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`), prepare como em `brain.md` e
leia o `BRAIN.md` do brain. Faça uma revisão de leitura: não corrija páginas, abra ações
ou promova conteúdo automaticamente.

Antes de conferir fontes externas por conector, siga a conferência de domínio e o
consentimento de `company.md`. Fonte bloqueada fica não verificável; não a leia.

## 1. Cobrir o escopo

Liste as páginas com `brain_list` e pagine se houver truncamento; leia por trechos com
`brain_read`. Priorize `wiki/topics/` e `wiki/processes/`, depois pessoas e reuniões.
Se usar busca para localizar candidatos, passe `include_superseded=true` para não perder
histórico. Separe achados de páginas atuais e substituídas. Se o escopo for parcial,
diga o que foi lido e o que falta; não declare o brain inteiro saudável.

Leia também `wiki/daily/<hoje>.md`. Se já tem **Saúde do brain** (ou **Brain health**),
compare os achados com essa seção. Agrupe os mesmos achados numa linha "já no pacote de
hoje"; não os liste como novos. Continue as demais checagens.

Leia ações e decisões direto do tracker: `tracker_list_actions(requester=<eu>, status=open)`,
`tracker_list_actions(waiting_on=<eu>, status=open)` e
`tracker_list_decisions(decider=<eu>, status=open)`. Sem tracker, pule suas checagens e diga
em uma linha que essa parte não foi conferida. Não use `tracker_digest` para esta revisão.

## 2. Evidência por afirmação

Em cada tema/processo, confira a evidência de **cada afirmação factual**, não só o número
de links no frontmatter. Leia as fontes disponíveis para conferir suporte e independência:
duas conversas/documentos diferentes que sustentem a mesma afirmação. Duas mensagens na
mesma thread, cópias, encaminhamentos e resumos do mesmo original contam como uma fonte.
Se não puder conferir a fonte ou sua independência, registre essa limitação sem confirmar.

Liste **todas as afirmações com só uma fonte independente**, inclusive as já marcadas
**`(a confirmar)`**. Se falta a marca, proponha incluí-la; não invente uma segunda fonte.
Liste também afirmações sem fonte. Pessoa e reunião mantêm a regra de uma fonte; os
demais tipos conservam sua regra. Dedução marcada `(inferido)` não vira fato confirmado.

Formato do relatório: página/linha ou seção, afirmação, fontes e identidades originais,
quantidade independente, marcador presente/ausente, limitação e correção proposta.
Exemplos:

- `wiki/topics/piloto.md`: “Piloto semanal”; duas mensagens de `thread-piloto` → **1 fonte**,
  sem marca → propor `(a confirmar)`.
- `wiki/processes/deploy.md`: “Exige aprovação (a confirmar)”; um documento → **1 fonte**,
  manter na lista até corroborar.
- `wiki/people/ana.md`: “Responsável pelo piloto”; uma conversa citada → regra atendida.

## 3. Outras pendências

Confira frontmatter e links quebrados; campos `supersedes` / `superseded_by` com alvo
ausente, autorreferência ou ciclo pedem revisão manual, sem apagar história. Consulte o
tracker para loops abertos há mais de 30 dias (`age_days`), fora espera de terceiro com
`review_at` no futuro. Proponha `tracker_close_action(status=wontfix, reason=perdeu_sentido)` com a evidência de
que perdeu o objeto; idade sozinha não basta para fechar. Liste operações ainda não
executadas em `## Para o tracker` depois de um dia.
Preserve a privacidade das fontes no relatório e não copie dados redigidos.

## 4. Checagens complementares

Todas as checagens só reportam e propõem. Nada é aplicado sem o ok da pessoa.

### Tracker

- Ação sev 1 com mais de 2 bumps: é problema de prioridade. Proponha escalar.
- Loop que é tarefa técnica da pessoa: proponha criar a issue no tracker técnico da pessoa
  e `tracker_close_action(status=moved)` com o link da issue como evidência.
- Decisão aberta com `deadline` vencido há mais de 7 dias: liste para revisão.
- Título de ação ou pergunta de decisão com mais de uns 100 caracteres, ou com o porquê e o
  histórico dentro: proponha o título curto e o resto no `context` (`tracker_update_action` /
  `tracker_update_decision`; leia o `context` atual antes, com `include_context=true`, só
  desses itens).

### Wiki

- Pedido anotado com "quem deve: ?", sem dono e fora do tracker: pergunte quem é e proponha
  criar a ação, conforme `tracker.md`.
- Conector obrigatório pendente em `## Fontes` da página da pessoa: lembre com o caminho
  `/setup-brain` (`os_get_skill(name="setup-brain")`). Confira os obrigatórios e as exceções
  aplicáveis na política da empresa, como no setup e em `company.md`. Para externos,
  obrigatórios viram recomendações. Não invente exigências nem cobre conector dispensado.
- Arquivo em `raw/` que nenhuma página em `wiki/` cita em `sources`: liste a fonte sem página.
  `raw/sessoes/` fica de fora: tem a checagem própria logo abaixo.
- Rascunho das sessões com mais de 2 dias ainda não organizado (`brain.md` → Rascunho das
  sessões): arquivo `raw/sessoes/AAAA-MM-DD.md` com data de antes de anteontem que nenhuma
  linha `sessoes` do `wiki/log.md` cita, ou com linhas depois da última lida. Liste o arquivo,
  a data e quantas linhas faltam, e proponha organizá-lo no próximo `/bomdia` (ou no
  `/fechar-pacote`). O lint não
  organiza.
- Memória curta (`brain.md` → Memória curta): `wiki/memory.md` com mais de 3.500 caracteres
  no total (frontmatter incluído; diga quantos), com `updated` de mais de 7 dias ou sem data, ou
  com `[[link]]` para página que não existe (procure a partir de `wiki/` e da raiz). Proponha o
  corte ou tirar o link; reescrever o arquivo inteiro fica com o `/fechar-pacote`. Sem o
  arquivo: proponha criá-lo no próximo `/fechar-pacote`.
- Página em `wiki/` sem nenhum `[[link]]` de entrada de outra página: liste como órfã.
- Página sem `visibility` no frontmatter: proponha preencher conforme `brain.md`.
- Página de 1:1 sem `sensitive: true`: proponha a marca.

### Promoção

Confira decisões tomadas há mais de 7 dias em `## Decisões`. Sem destino marcado
(`_destino: …_` ou o `promoted:` de antes), sem registro de `decision_not_shared` e sem a
marca "não promovida", proponha `/promover`, uma de cada vez: ele pergunta se a decisão muda
uma regra (vai para o processo ou a política), dá a direção (sugestão ao Compass) ou fica no
tracker. Linha marcada "não promovida" já teve resposta da pessoa e não volta a ser proposta.
Não proponha promover conteúdo sensível. Para seguir, leia `os_get_skill(name="promover")`
e respeite o consentimento de quem decidiu.

Quando a pessoa disser que a decisão fica no brain dela, marque a linha com
`_não promovida: fica no second brain, decisão de @quem em DATA_`, como resposta aprovada.
Se houver decisão no tracker, registre `decision_not_shared` sem conteúdo, conforme
`tracker.md`. Sem tracker, guarde a operação aprovada em `## Para o tracker`.

### Coerência

- Contradições entre páginas: cite as duas frases literalmente, com os caminhos.
- `wiki/index.md` desatualizado em relação aos arquivos existentes: proponha atualizar.
- `wiki/overview.md` com mais de 10 ingests desde a última reescrita: conte pelo
  `wiki/log.md` e proponha reescrever. Sem histórico suficiente, declare a limitação.

## 5. Entregar e aplicar o aprovado

Entregue achados e propostas. Só aplique correções que a pessoa aprove, relendo o trecho
com `base_head` conforme `armadilhas.md`; nunca remova `(a confirmar)` por contagem mecânica.
Operações do tracker seguem os campos e guardas de `tracker.md`, inclusive evidência e
`expect_title_contains` ao fechar. Só registre sugestões e resultados após o ok.
Se houve escrita aprovada, confira o resultado e registre no `wiki/log.md`:
`## [AAAA-MM-DD] lint | N achados, N corrigidos`. Siga o backup de `brain.md`.
Revisão só de leitura não escreve nem faz backup.
