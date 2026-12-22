---
name: sweep
description: Varre as fontes (chat, e-mail, agenda, documentos) desde o último sweep, classifica cada item e propõe ações, decisões, fechamentos e páginas da wiki para a pessoa aprovar.
when: a pessoa pede sweep, varredura, "o que ficou aberto", ou digita /sweep
aliases: varredura
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /sweep

Antes de ler pessoas ou conteúdo de conectores, siga a conferência de domínio e o
consentimento de `company.md`: mostre o workspace, compare com {{account_domains}} e espere
o ok. Domínio diferente ou não verificável bloqueia leitura e oferta de importação.
Fonte que este ritual não conseguiu ler (sem conector nesta sessão, ou domínio que bloqueia) é
dita numa linha curta no topo: “Não lido hoje: Gmail”. Sem instrução para conectar nem link, e sem
repetir dentro das seções; como conectar se responde quando a pessoa pergunta (`company.md`).
Para externos, pule a coleta de fontes da empresa pelas contas próprias e siga com
o brain e o tracker acessíveis; não cobre conectores obrigatórios.

O Playbook não é lugar para buscar assuntos sensíveis (RH,
salário, saúde, vida pessoal, 1:1 ou desligamento). Não faça essas buscas; siga a
transparência e as exclusões do log descritas em `company.md`.

Responda na língua da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`). Antes de coletar, siga `company.md`
para os conectores/políticas da empresa e `compass.md` para o Compass atual. Prepare como no
`/bomdia` (`brain_status`, `BRAIN.md`, e-mail do login). Leia `os_get_compass` antes de priorizar os achados (`compass.md`), e o organograma
e a lista confirmada de conectores no Playbook (`company.md`). {{connectors}}
é só fallback quando a lista não existe; fonte sem conector sai em uma linha.
Respeite fontes excluídas em ## Fontes, inclusive DMs e reuniões.

**Janela**: da última linha `## [` com `sweep` em `wiki/log.md` até agora. A pessoa pode dar
outra ("últimos 30 dias", "desde sexta"). **Fontes**: as de `## Fontes` em
`wiki/people/<e-mail>.md`; sem a página, pergunte quais canais, e-mails e agendas incluir. Nunca amplie
o escopo sem a confirmação e a conferência do workspace.

## 1. Coletar

- **Chat**: em cada canal da lista, as mensagens da pessoa na janela. Para cada pedido ou
  pergunta, leia a thread e veja se quem foi pedido respondeu. Também DMs com pedidos para
  ou da pessoa.
- **E-mail**: threads em que ela mandou algo e não teve resposta, ou recebeu pedido e não
  respondeu.
- **Agenda**: reuniões da janela sem página em `wiki/meetings/`, e as notas de cada uma
  ({{meeting_notes}}).
- **Tracker**: `tracker_list_actions(requester=<eu>, status=open)`. Para cada ação, confira na
  fonte se houve resposta depois de `asked_at`. A lista vem sem `context`; peça
  `include_context=true` só se, para alguma, título e fonte não bastam para saber o que se
  espera (`tracker.md` → Ler o `context`). Sem tracker, diga em uma linha que não deu
  para conferir.

## 2. Classificar

Tabela de classificação do `BRAIN.md` do brain. Para cada item: tipo, pessoas, projeto
(slug, se der), sev ou prioridade, e uma linha de descrição.

`open-loop` e `commitment` só com pedido explícito a uma pessoa nomeada (ou promessa a
alguém), ainda sem resposta (`tracker.md` → Regras). Conversa resolvida na hora, pedido
difuso a um canal, item de plano e pendência deduzida são `info` ou `noise`. Antes de propor,
procure a mesma pendência no tracker (`tracker_list_actions(waiting_on=<quem deve>)`): se já
existe, é nota ou update (o `context` só muda se o porquê mudou), não ação nova.

Para cada afirmação destinada a tema/processo, agrupe a evidência por conversa ou documento
original (`brain.md` → Evidência por afirmação). Exija duas fontes independentes que a
sustentem; duas mensagens na mesma thread ou um resumo dela contam como uma. Com só uma,
proponha a frase com a citação e **`(a confirmar)`**. Não remova a marca de uma afirmação
existente até achar a segunda fonte independente. Pessoa e reunião mantêm uma fonte.
Exemplo: `O piloto é semanal (a confirmar). [[raw/chat/thread-piloto]]`; só com outro
documento independente que confirme: `O piloto é semanal. [[raw/chat/thread-piloto]]
[[raw/drive/plano-piloto]]`. Sem fonte, não apresente como fato.

## 3. Apresentar e esperar

Leia o Compass atual e ordene as propostas pelos seus critérios, antes de apresentar.
Cada item que veio de uma fonte leva o link dela ao lado ou diz de onde veio (`brain.md` → Fonte com link).
Cite os itens já no tracker no formato de `tracker.md` → Item citado leva título.

- **Fechar**: ações com evidência de resposta, citando a mensagem que fecha (o `evidence`).
- **Abrir**: ações e compromissos novos, com os campos do `tracker_create_action`: título
  curto, `context` (por quê, de onde veio, com link, o que já foi tentado), e-mail de quem deve,
  sev, fonte, prazo, projeto (`tracker.md` → Título curto, explicação no `context`). Mais de uma
  entrega: uma ação por entrega.
  Quem trava é de fora: `waiting_external` e `review_at`. Só mudou de dono: update.
- **Decidir**: decisões novas, com a pergunta curta, o `context` (as opções e o que acontece
  depois de cada uma), `decider_email`, prazo e prioridade.
- **Técnico**: itens `technical`, com título sugerido para o tracker técnico da pessoa.

Mais: reuniões a ingerir e páginas de pessoa, projeto, tema ou processo que vão nascer ou
mudar, com as afirmações `(a confirmar)` e as fontes de cada uma visíveis na proposta.
**Pare aqui e espere o ok.** A pessoa pode cortar, mudar sev, corrigir quem deve.


O servidor redige CPF, telefone, cartão e e-mail pessoal em `raw/` antes de persistir,
conforme a política da empresa, usando `[cpf]`, `[telefone]`, `[cartao]` e
`[email-pessoal]`. Não tente reconstruir nem reintroduzir dados redigidos, inclusive na wiki.
Se precisar do contato de uma pessoa, cite o link da fonte original em vez de copiá-lo.

## 4. Escrever

Só o aprovado, depois de `armadilhas.md`:

1. `raw/<fonte>/AAAA-MM-DD-<slug>.md` com a cópia de cada thread ou e-mail novo.
2. Tracker: `tracker_create_action` (com o título e o `context` aprovados), `tracker_close_action`,
   `tracker_bump_action`, `tracker_create_decision` (cite a decisão no mesmo formato na página de origem). Sem tracker:
   `## Para o tracker` no `wiki/daily/` do dia.
3. Cada item proposto e aprovado, mudado ou cortado: `tracker_create_suggestion` e
   `tracker_suggestion_outcome` (followed, deviated, ignored).
4. Páginas em `wiki/threads/`, `wiki/meetings/`, `wiki/people/`, `wiki/projects/`,
   `wiki/topics/`, `wiki/processes/`, e o `wiki/index.md`, aplicando a evidência por
   afirmação. Só registre supersessão de página inteira quando essa substituição foi
   aprovada; preserve a antiga e siga o formato de `brain.md`.
5. `wiki/log.md`: `## [AAAA-MM-DD] sweep | fontes desde DATA: N itens, N loops novos, N
   fechados, N decisões`.
6. Pasta no disco: o backup do fim de `brain.md`.
