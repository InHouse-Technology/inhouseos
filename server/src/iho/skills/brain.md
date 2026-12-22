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

Depois, `brain_me`: numa página, o que a pessoa definiu (anotações automáticas, permissões por
tipo de ação, estilo, preferências para os rituais, que ajustam o padrão só dentro deles), o
texto dela, os conectores, a página dela e a memória curta; brain antigo é lido nos lugares
antigos. O schema, com a tabela de classificação, é o `BRAIN.md` (`brain_read(path="BRAIN.md")`;
`CLAUDE.md` em brains antigos). Preferência, estilo ou permissão que a pessoa declara vai por
`brain_set_me`, com o motivo, nunca editando arquivo.

## Fonte com link

Em toda resposta, seja ritual ou pergunta livre, ponha o link da fonte ao lado de cada
fato. Não junte os links no fim. Um link basta para fatos seguidos da mesma fonte.

No Slack, use o permalink da mensagem ou da thread. No e-mail, use o link da mensagem
ou da conversa no cliente de e-mail. Para reunião, use o wikilink da página no brain
ou, enquanto ela não existir, o link das notas ou da gravação. Para documento ou arquivo
do Drive, use o link dele. No tracker, use o link da ação ou decisão. Para páginas do
brain, use o wikilink e, se a página trouxer o link da fonte original, inclua esse também.

Use só links que o conector ou a ferramenta devolveu (`permalink`, `url`, `link`). Nunca
monte nem adivinhe um link. Sem link, diga de onde veio (“e-mail da Ana de ontem, sem link”).
Nos rituais, “com link” remete a esta regra. Para gravar no brain, siga **Evidência por afirmação**.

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
| `BRAIN.md` | schema do brain e tabela de classificação (`CLAUDE.md` em brains antigos) |
| `wiki/me/settings.json` | configurações, permissões, estilo e preferências para os rituais; só muda por `brain_set_me` |
| `wiki/me/about.md` | o texto livre da pessoa sobre como trabalha |
| `wiki/log.md` | uma linha por operação, só cresce: `## [AAAA-MM-DD] <operação> \| <resumo>` |
| `wiki/daily/AAAA-MM-DD.md` | o pacote do dia e o fechamento; os rituais gravam conforme **Anotações automáticas** |
| `wiki/people/<e-mail>.md` | a página da própria pessoa: canais e fontes em `## Fontes` |
| `wiki/me/connectors.md` | status privado dos conectores: connector, status (`connected`, `missing`, `excepted`), checked (`YYYY-MM-DD`) e motivo de exceção |
| `wiki/meetings/`, `wiki/people/`, `wiki/projects/`, `wiki/threads/`, `wiki/topics/`, `wiki/processes/` | páginas da wiki |
| `raw/<fonte>/AAAA-MM-DD-<slug>.md` | cópia imutável de cada fonte ingerida; nunca se edita |
| `raw/sessoes/AAAA-MM-DD.md` | rascunho do dia que as sessões preenchem só por acréscimo; ver **Rascunho das sessões** |
| `raw/sessoes/threads/AAAA-MM/` | uma sessão por conversa, só por acréscimo pelas tools de sessão; ver **Sessões** |
| `wiki/memory.md` | a memória curta: o resumo que os rituais leem primeiro; ver **Memória curta** |

Página nova leva frontmatter com `title`, `visibility: private` e, se for 1:1, RH,
remuneração, saúde ou vida pessoal, `sensitive: true`.

## Anotações automáticas

Nada de uma conversa fica guardado sem a pessoa saber, e ela pode dizer não. `autosave` (em
`wiki/me/settings.json` do brain dela; `iho_whoami` e `brain_status` o devolvem) é uma resposta só,
e cobre exatamente isto, no brain dela:

- as **sessões** e o **rascunho das sessões** (`raw/sessoes/`, abaixo);
- a **memória curta** (`wiki/memory.md`, abaixo), inclusive a seção Como trabalha;
- as páginas que os rituais escrevem: páginas de reunião e a cópia das notas em `raw/meet/`,
  `wiki/daily/`, `wiki/weekly/`, `wiki/me/connectors.md` e as linhas do `wiki/log.md`.

Uma regra para tudo isso, em todo ritual e conversa:

- `true` (o padrão, que vale também para quem nunca respondeu): grava sem perguntar a cada vez, e
  o ritual ou a sessão diz o que gravou (uma linha; na memória curta, o diff curto no fim, para a
  pessoa ajustar).
- `false` (ela disse não): mostra o que gravaria e só grava com um sim, um ok para o lote. Sem esse ok nada é gravado, e a janela do próximo ritual começa na última
  linha que houver no `wiki/log.md`. Fora de ritual, depois de um `false` a sessão não oferece
  anotar: só o que a pessoa pedir (**Rascunho das sessões**).

O resto fica fora dessa resposta e sempre espera o ok: as outras páginas da wiki (pessoas,
projetos, temas, decisões), o `wiki/index.md`, o tracker e reunião sensível.

**O aviso, uma vez.** As anotações automáticas vêm ligadas: só um `false` as desliga. O
`/setup-brain` avisa o que é anotado sozinho e oferece desligar; depois disso nenhum ritual
pergunta de novo, e a pessoa traz o assunto quando quiser. A resposta vai para
`brain_set_autosave`, e ela muda quando quiser ("pare de anotar sozinho", "pode anotar").

## Sessões

Toda conversa que usa o conector é uma sessão (com `autosave` `false`, só a pedido:
`asked=true`). `brain_session_start` no começo: título curto, objetivo, até 5 tags de assunto
(as do wiki, quando há página) e `parent` se outra sessão ou rotina a abriu. Conversa curta, sem
nada em aberto, abre já como `done`, com o resultado em `note`. Se voltar `existing`, siga
nela. Guarde o `id` (perdido num resumo, `brain_sessions(text=...)` acha).
`brain_session_update` quando o estado muda (`waiting`, `done`, `abandoned`) e no fim, com o que
ficou e o próximo passo; em andamento é só o `active` explícito. Cite as de `related` com a
`url` quando ajudam, sem inventar ligação. OL tocada: a tag `ol/OL-NNNN` na sessão e a `url`
dela nos `context_links` da OL, com o rótulo `sessão de <nome> (privada)` (outra pessoa recebe
acesso negado), junto da mudança aprovada no tracker. O arquivo é `raw/`: não se edita à mão.

## Rascunho das sessões

Numa conversa de trabalho, com `autosave` `true`, a sessão anota o que a conversa gerou sem pedir
o ok a cada vez. Com `false` (ela disse não), não oferece a cada conversa: só anota quando a
pessoa pede ("anota isso"). Sempre só por acréscimo
(`brain_append`), em `raw/sessoes/AAAA-MM-DD.md`: uma linha por
assunto, `- [s:id][repo ou tema] texto curto` (o `id` da sessão; sem sessão, sem o `[s:id]`), com link ou fonte, dizendo se a decisão foi tomada ou
só discutida. É fonte bruta como o resto de `raw/`: depois de anotada, a linha não se reescreve
nem se apaga (o pedido de remoção da pessoa continua valendo). Quem organiza: o `/bomdia`
(os dias anteriores), o `/fechar-pacote` (inclusive o de hoje) e, na semana, o `/sextou`; o
`/lint` só aponta o que ficou para trás.

**O que falta organizar.** Cada rodada grava no `wiki/log.md` uma linha `sessoes` com os
arquivos e as linhas lidas (formato abaixo). Ache essas linhas com
`brain_search(query="] sessoes |", prefix="wiki/log.md")` e os arquivos com
`brain_list(prefix="raw/sessoes/")`, só os do dia (as sessões em `raw/sessoes/threads/` ficam
fora dessa conta). Pendente é o arquivo que nenhuma linha `sessoes` cita e,
num arquivo já citado, o que vem depois da última linha lida (o arquivo de hoje cresce até o
fim do dia). Leia só o pendente, com `brain_read` e `offset`.

**Organizar, linha a linha.** Classifique cada linha pela tabela do `BRAIN.md` e leia a página
de destino antes de propor:

- Fato novo sobre pessoa, projeto, cliente ou tema, e entrega (PR, deploy, com link): o trecho
  na página certa de `wiki/` (pessoa, projeto, tema, reunião), citando
  `[[raw/sessoes/AAAA-MM-DD]]` ao lado da afirmação (e, quando ajuda, a sessão do `[s:id]`). Uma linha do rascunho é uma fonte: em tema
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
`## Para o tracker` do `wiki/daily/` de hoje). Depois, a linha do log, por **Anotações
automáticas** como toda linha do log, também quando tudo ficou sem destino ou foi recusado (linha apresentada e respondida conta como lida; arquivo
que a pessoa deixou para depois fica de fora):
`## [AAAA-MM-DD] sessoes | raw/sessoes/2026-11-26.md (1-12), raw/sessoes/2026-11-27.md (1-6); N páginas, N propostas de tracker (N aprovadas), N sem destino`.
O arquivo em `raw/sessoes/` fica como está.

## Memória curta

`wiki/memory.md` é o resumo curto do trabalho da pessoa que os rituais leem primeiro, sem
abrir o resto do brain.
Não substitui o `wiki/index.md` (o catálogo) nem o `wiki/overview.md` (a síntese longa). No
máximo **3.500 caracteres no total, frontmatter incluído**, no idioma do brain. Frontmatter:
`title`, `updated: AAAA-MM-DD` (o dia da última escrita) e `visibility: private`. Cinco
seções, nesta ordem, em linhas curtas:

1. **Como trabalha**: como a pessoa gosta de trabalhar, como notas com que ela concordou
   ("prefere X", "não faz Y"), das preferências dela (`brain_me`) e do que ela
   pediu.
2. **Em jogo agora**: de 3 a 7 itens, cada um com o `[[link]]` da página da wiki
   (`[[projects/<slug>]]`, `[[topics/<slug>]]`).
3. **Projetos ativos**: os dela, slug e uma linha.
4. **Decisões e pendências quentes**: cite `OL-NNNN` e `D-NNNN` no formato de
   `tracker.md` → Item citado leva título.
5. **Com quem mais fala nesta semana**: nome e assunto, uma linha cada.

Nada sensível (RH, saúde, remuneração, vida
pessoal, 1:1), nada que venha de página `sensitive: true`, nenhum segredo, token ou dado
redigido. Na dúvida, fica fora.

**Reescrever** (`/fechar-pacote` todo dia, `/sextou` na revisão da semana, `/setup-brain` na
primeira versão, `/bomdia` só quando o arquivo está velho): leia o arquivo anterior e reescreva-o inteiro, não acrescente. O que saiu de
pauta sai; link para página que não existe sai. Passou de 3.500 caracteres: corte o menos
quente antes de gravar. Depois, **Anotações automáticas**, igual em todo ritual: com
`autosave` `true`, grave e mostre o diff curto (as linhas que saem e as que entram) no fim do
ritual, para a pessoa ajustar; sem ele, mostre o diff junto das outras propostas e só grave com
um sim. Grave por `brain_push` com `base_head` (sem arquivo, crie), com o `updated` de hoje. O
`/bomdia` lê o arquivo todo dia e só o reescreve quando o `updated` é anterior a ontem (o
`/fechar-pacote` não rodou na véspera) ou não há arquivo: a partir do último `## Fechamento` em
`wiki/daily/`, do `raw/sessoes/` de ontem e de hoje, do overview, do arquivo anterior e do que o
pacote trouxe. Nada mudou: nenhuma linha.

**Fora de ritual**, só um pedido direto da pessoa ("lembre que eu prefiro X") muda o arquivo,
e só a seção **Como trabalha**: grave antes em `brain_set_me`, depois `brain_edit` da linha, o `updated` de hoje e uma linha no fim
da resposta dizendo o que mudou. O resto do arquivo espera o ritual. O `/lint` só aponta.
Prioridade ou direção da empresa ou do time não é preferência pessoal: antes de gravar, siga
Prioridade declarada na conversa, em `os_get_skill(name="compass", doc="compass.md")`.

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
bomdia atualiza quando o status mudar; os dois por **Anotações automáticas**. Leia antes, grave com head lido e releia para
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

Leia e escreva os arquivos direto. O `BRAIN.md` é o schema; os rituais o leem por este
servidor, e nenhum arquivo do brain tem nome para um assistente carregar sozinho. Para restaurar numa máquina nova, `brain_download_link` e o
comando `curl` que ele devolve. No fim de toda skill que escreveu, backup: `brain_status` para
o `head`, depois `brain_upload_link(message, base_head=<head lido no início>)` e o `curl` que
ele devolve, na raiz do brain, um `-F` por arquivo mudado (`-F 'delete=<caminho>'` para apagar).
Se o servidor andou desde o início da sessão, nada é gravado: baixe de novo, junte e suba.

Em `brain_search(brain="company")`, o Playbook não é lugar para buscar assuntos sensíveis (RH, salário, saúde, vida pessoal, 1:1 ou desligamento). Buscas elegíveis sem resultados geram contagens semanais para admins; termos sensíveis/sinalizados são descartados. Buscas nos demais brains nunca são registradas.
