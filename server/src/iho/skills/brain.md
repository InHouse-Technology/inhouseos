---
title: Second brain no servidor
---

# Second brain

O second brain de cada pessoa é um repo git no servidor do InHouseOS de {{company}}
({{server}}). O repo vem do login: as ferramentas `brain_*` só alcançam o brain de quem
chama, e ninguém lê o de outra pessoa. Toda escrita pelo servidor já é um commit; não há
backup a fazer depois.

## Antes de tudo

`brain_status`. Se o brain não existe, diga em uma linha e ofereça criá-lo agora
(`brain_bootstrap`, a partir do modelo; o "pode" da pessoa é o ok). Sem brain, a skill
segue com o que não depende dele (agenda, chat, e-mail, tracker), a janela é de 24h e
nada é gravado no brain até ele existir.

Depois, leia o `CLAUDE.md` do brain (`brain_read(path="CLAUDE.md")`): é o schema dele, com
a tabela de classificação e as regras pessoais da pessoa. Regra pessoal vale mais que o
padrão da skill.

## Qual caminho

Durante /setup-brain, use as ferramentas do servidor em todos os passos, inclusive
sweep e primeiro pacote, mesmo com pasta aberta. Concilie alterações locais pendentes
antes; não grave sobre elas nem alterne modos. Depois, atualize a pasta antes de voltar
ao fluxo local abaixo. Nenhum comando de terminal é requisito do onboarding.

| Onde a sessão roda | Caminho |
|---|---|
| Chat sem shell (claude.ai, Cowork, ChatGPT) | **pelo servidor**, trecho a trecho (tabela abaixo) |
| Agente com shell e a pasta do brain aberta (Claude Code, Codex) | arquivos no disco, com `grep` e leitura por linha; no fim, o backup por `brain_upload_link` |

Nunca traga o brain inteiro para a conversa: ele cresce toda semana e passa de centenas de
milhares de tokens. `brain_pull` é só para um arquivo pequeno que você sabe que precisa inteiro.

## Pelo servidor

| No disco | Pelo servidor |
|---|---|
| `ls`, `find` | `brain_list(prefix, depth)`; comece por `depth=2` |
| `grep -rn` | `brain_search(query, prefix, context)`; ignora caixa e acento; `files_only=true` para só saber onde |
| ler, `head`, `tail` | `brain_read(path, offset, limit)`; `offset` negativo lê o fim |
| `>>` no fim de um arquivo | `brain_append(path, text, message)` |
| editar um trecho | `brain_edit(path, old, new, message)`, com `old` lido antes por `brain_read` |
| criar arquivo novo (daily, página) | `brain_push(files=[{path, content}], message)` só com esse arquivo |

Caminho de leitura: `wiki/index.md` por `brain_read` para achar a página; `brain_search` para
nome, `OL-NNNN` ou tema; `brain_read` só no trecho achado. A última linha do log:
`brain_read(path="wiki/log.md", offset=-10)`.

`brain_edit` e `brain_push` aceitam `base_head`: o `head` que você leu. Se outra sessão
gravou no meio, nada é escrito e a resposta diz o que mudou; releia e refaça a edição.


O servidor redige CPF, telefone, cartão e e-mail pessoal em `raw/` antes de persistir,
conforme a política da empresa, usando `[cpf]`, `[telefone]`, `[cartao]` e
`[email-pessoal]`. Não tente reconstruir nem reintroduzir dados redigidos, inclusive na wiki.
Se precisar do contato de uma pessoa, cite o link da fonte original em vez de copiá-lo.

## Arquivos que as skills usam

| Arquivo | O que é |
|---|---|
| `CLAUDE.md` | schema do brain e regras pessoais |
| `wiki/log.md` | uma linha por operação, só cresce: `## [AAAA-MM-DD] <operação> \| <resumo>` |
| `wiki/daily/AAAA-MM-DD.md` | o pacote do dia e o fechamento; derivado, a skill escreve direto |
| `wiki/people/<e-mail>.md` | a página da própria pessoa: canais e fontes em `## Fontes` |
| `wiki/me/connectors.md` | status privado dos conectores: connector, status (`connected`, `missing`, `excepted`), checked (`YYYY-MM-DD`) e motivo de exceção |
| `wiki/meetings/`, `wiki/people/`, `wiki/projects/`, `wiki/threads/`, `wiki/topics/`, `wiki/processes/` | páginas da wiki |
| `raw/<fonte>/AAAA-MM-DD-<slug>.md` | cópia imutável de cada fonte ingerida; nunca se edita |
| `raw/sessoes/AAAA-MM-DD.md` | rascunho do dia que as sessões preenchem só por acréscimo; ver **Rascunho das sessões** |

Página nova leva frontmatter com `title`, `visibility: private` e, se for 1:1, RH,
remuneração, saúde ou vida pessoal, `sensitive: true`.

## Rascunho das sessões

Em toda conversa (as instruções do servidor mandam), uma sessão anota sem pedir o ok o que a
conversa gerou, só por acréscimo (`brain_append`), em `raw/sessoes/AAAA-MM-DD.md`: uma linha por
assunto, `- [repo ou tema] texto curto`, com link ou fonte, dizendo se a decisão foi tomada ou
só discutida. É fonte bruta como o resto de `raw/`: depois de anotada, a linha não se reescreve
nem se apaga (o pedido de remoção da pessoa continua valendo). Quem organiza: o `/bomdia`
(os dias anteriores), o `/fechar-pacote` (inclusive o de hoje) e, na semana, o `/sextou`; o
`/lint` só aponta o que ficou para trás.

**O que falta organizar.** Cada rodada grava no `wiki/log.md` uma linha `sessoes` com os
arquivos e as linhas lidas (formato abaixo). Ache essas linhas com
`brain_search(query="] sessoes |", prefix="wiki/log.md")` e os arquivos com
`brain_list(prefix="raw/sessoes/")`. Pendente é o arquivo que nenhuma linha `sessoes` cita e,
num arquivo já citado, o que vem depois da última linha lida (o arquivo de hoje cresce até o
fim do dia). Leia só o pendente, com `brain_read` e `offset`.

**Organizar, linha a linha.** Classifique cada linha pela tabela do `CLAUDE.md` e leia a página
de destino antes de propor:

- Fato novo sobre pessoa, projeto, cliente ou tema, e entrega (PR, deploy, com link): o trecho
  na página certa de `wiki/` (pessoa, projeto, tema, reunião), citando
  `[[raw/sessoes/AAAA-MM-DD]]` ao lado da afirmação. Uma linha do rascunho é uma fonte: em tema
  e processo, `(a confirmar)` até haver outra independente (**Evidência por afirmação**).
- Linha que aponta página desatualizada: a correção, conferida na fonte que a linha cita
  (tracker, link), com o texto velho riscado e `supersedes:`.
- Decisão **tomada**: em `## Decisões` da página, com data, quem decidiu e a fonte; se ainda não
  está no tracker, a proposta de `tracker_create_decision` e `tracker_decide` (`tracker.md`).
- Decisão **só discutida**, ou linha que não diz: nunca vira decisão, nem na wiki nem no tracker.
  Entra na página como discussão em aberto, com a data.
- Pedido, promessa, ação com dono ou prazo: a proposta de `tracker_create_action` (título curto
  e `context` que cita o rascunho como origem), depois de conferir no tracker que ela não existe. Tarefa técnica da própria pessoa não entra.
- Nada novo, ou já na wiki ou no tracker: "sem destino", em uma linha.

Mostre uma proposta curta por linha e peça um ok para o lote da wiki. O tracker é sempre
**proposta**, aprovada item a item ou em bloco; nunca escreva nele direto. Com o ok: as páginas,
o `wiki/index.md` (página nova ou resumo que mudou) e o tracker aprovado (sem tracker,
`## Para o tracker` do `wiki/daily/` de hoje). Depois, sempre, a linha do log, também quando
tudo ficou sem destino ou foi recusado (linha apresentada e respondida conta como lida; arquivo
que a pessoa deixou para depois fica de fora):
`## [AAAA-MM-DD] sessoes | raw/sessoes/2026-11-26.md (1-12), raw/sessoes/2026-11-27.md (1-6); N páginas, N propostas de tracker (N aprovadas), N sem destino`.
O arquivo em `raw/sessoes/` fica como está.

## O que não guardar

O brain é sobre o trabalho da pessoa. As fontes trazem dados de outras pessoas, e o
brain não é lugar para eles. Vale para toda skill que escreve no brain (ingest, sweep,
bomdia, fechar-pacote, reuniao e as demais), em wiki/ e em raw/:
- Sobre terceiros (colegas, clientes, familiares), nunca grave dados de crianças ou
  dependentes (inclusive escola e rotina), saúde, religião, vida sexual, filiação
  sindical, biometria, origem racial ou étnica, opinião política nem finanças pessoais
  em detalhe.
- Quando um desses dados aparece numa fonte, grave só o fato de trabalho ("ausente em
  12/11, assunto de família") ou nada. Em raw/, troque o trecho por `[omitido]` ao criar a
  cópia, em vez de copiá-lo.
- 1:1, RH e remuneração: `sensitive: true`, nunca promovidos para o Playbook, título
  neutro no tracker.
- A pessoa pode pedir a qualquer momento para remover algo. Apague o arquivo com
  `brain_push` (`delete: true`), inclusive em raw/ (é a única exceção a não mexer em raw/),
  tire as referências nas outras páginas e anote no wiki/log.md só que houve uma
  remoção, sem repetir o conteúdo. Diga que o histórico de versões do brain ainda guarda a
  cópia anterior até o brain ser excluído.

`wiki/me/connectors.md` leva `title` e `visibility: private`. Use uma tabela com as
colunas `connector`, `status`, `checked`, `exception`; uma linha por conector e categoria
quando necessário. Guarde só metadados de status e motivo da exceção confirmada,
nunca conteúdo de fontes, senhas ou tokens. Setup-brain registra a conferência;
bomdia atualiza quando o status mudar. Leia antes, grave com head lido e releia para
verificar, pelo caminho de sync desta página. Não publique nem promova esse status
para o Playbook ou tracker; admins nunca leem brains pessoais. Essa página não
altera a política da empresa nem cria uma visão administrativa.

## Evidência por afirmação

Em páginas de **tema ou processo** (`wiki/topics/`, `wiki/processes/`, inclusive no Playbook),
cada afirmação factual precisa de **duas fontes independentes**:
conversas ou documentos diferentes. Duas mensagens da mesma thread, mesmo de pessoas
diferentes, contam como uma fonte. Cópias, encaminhamentos, exports e resumos do mesmo
original também contam como uma. Se a independência for incerta, mantenha a dúvida.
Cite as fontes junto da afirmação; a lista `sources` da página não basta por si só.

Com uma fonte, escreva **`(a confirmar)`** e mantenha a citação. Só retire o marcador quando
outra fonte independente sustentar a mesma afirmação. Sem fonte, não escreva como fato;
liste para revisão. Inferência continua `(inferido)`, mesmo com citações.
Páginas de **pessoa e reunião** continuam com uma fonte; os demais tipos mantêm sua regra.
Ao copiar uma afirmação de reunião para tema/processo, aplique a regra de duas fontes.

Exemplos (alternativas da mesma afirmação):

- Tema/processo: `O lote é semanal (a confirmar). [[raw/chat/thread-a]]`
- Tema/processo confirmado: `O lote é semanal. [[raw/chat/thread-a]] [[raw/drive/manual]]`
- Pessoa: `Ana é dona do piloto. [[raw/chat/responsaveis]]`
- Reunião: `O grupo combinou um lote semanal. [[raw/meet/2026-11-02-piloto]]`

O `/lint` lista afirmações de tema/processo com menos de duas fontes independentes,
inclusive as já marcadas `(a confirmar)`, com página, trecho, fontes e o que falta.

## Versões de páginas na busca

Correções de trechos mantêm o texto riscado e a nota `supersedes:` no corpo. Só para
substituir uma página inteira, mantenha os arquivos e escreva no frontmatter inicial:
`supersedes: wiki/processes/piloto-v1.md` na nova ou
`superseded_by: wiki/processes/piloto-v2.md` na antiga (preferencialmente ambos).
Aceita caminho relativo à raiz do mesmo brain, lista em linha ou em bloco e wikilink
entre aspas. Prefira caminhos com `.md`. Não há inferência automática de substituição.

`brain_search` oculta páginas substituídas por padrão, antes de contar/limitar resultados.
Para histórico, use `include_superseded=true`; resultados antigos levam `superseded: true`,
inclusive com `files_only=true`. A nova página pode estar fora do prefixo ou não conter a
consulta. Cadeias ocultam versões anteriores; links quebrados, autorreferências e membros
de ciclos ficam visíveis para revisão. Sem esses metadados, a busca se comporta como antes.
`brain_read` e `brain_list` continuam mostrando o histórico autorizado. Notas no corpo não
substituem a página inteira. Uma página sem metadados só é ocultada se outra página no
mesmo brain autorizado a substituir explicitamente. Não invente uma segunda fonte nem
promova conteúdo privado ou sensível para satisfazer a contagem.

## Com a pasta no disco (Claude Code, Codex)

Leia e escreva os arquivos direto. O `CLAUDE.md` é o schema para qualquer agente; o `AGENTS.md`
da raiz só aponta para ele, para quem o procura por esse nome (Codex). Brain sem `AGENTS.md` (criado
antes dele): crie-o com uma linha que mande ler o `CLAUDE.md` e inclua no backup. Para restaurar numa máquina nova, `brain_download_link` e o
comando `curl` que ele devolve. No fim de toda skill que escreveu, backup: `brain_status` para
o `head`, depois `brain_upload_link(message, base_head=<head lido no início>)` e o `curl` que
ele devolve, na raiz do brain, um `-F` por arquivo mudado (`-F 'delete=<caminho>'` para apagar).
Se o servidor andou desde o início da sessão, nada é gravado: baixe de novo, junte e suba.

Em `brain_search(brain="company")`, o Playbook não é lugar para buscar assuntos sensíveis (RH, salário, saúde, vida pessoal, 1:1 ou desligamento). Buscas elegíveis sem resultados geram contagens semanais para admins; termos sensíveis/sinalizados são descartados. Buscas nos demais brains nunca são registradas.
