# Playbook: contrato de leitura e escrita

O Playbook é como a empresa trabalha: processos, políticas, organograma, ritos e quem é dono
de cada coisa. Todo o time lê; só quem tem permissão escreve. Fica no brain `company`.
Ele responde "qual é a regra hoje?". Decisões e projetos não moram aqui (veja **Decisões e
projetos** abaixo).

Playbooks específicos que a empresa tenha (por exemplo, "Playbook B2B") são capítulos do
Playbook; "o Playbook", sozinho, é sempre o da empresa.

## Conferir a empresa do conector antes de ler

Antes de qualquer leitura de pessoas ou conteúdo por conector, inclusive diretório,
perfil, busca, teste de acesso, descoberta de canais e notas, chame `iho_whoami` para
conferir a instância. O domínio provado da empresa é **{{domain}}**, de `company.domain`
nas configurações devolvidas por `os_get_skill`. As contas da empresa vivem nos domínios
**{{account_domains}}**, de `connectors.account_domains` em `wiki/settings.json`; sem
lista válida, o alvo é o domínio provado. `iho_whoami.domain` é o domínio da pessoa;
use o domínio do e-mail autenticado para classificá-la, nunca para trocar o alvo.
Pessoa com domínio fora dessa lista é externa: obrigatórios viram recomendações,
não bloqueiam setup nem geram cobranças no pacote. Nunca importe fontes da empresa
pelas contas próprias de uma pessoa externa, mesmo com workspace de domínio aceito.

Use somente metadados de conta/workspace para identificar o conector: nome e ID do
workspace/tenant, conta conectada e domínio corporativo verificado. Não leia diretório,
perfis, mensagens ou documentos para descobrir a qual empresa ele pertence. Nome
parecido, slug do Slack, e-mail da pessoa ou conector disponível não comprovam vínculo.

Compare o domínio verificado do workspace/conta com {{account_domains}}, sem distinguir
maiúsculas e minúsculas, por igualdade exata, sem aceitar sufixos ou subdomínios por
suposição: basta corresponder a um dos domínios da lista.
Mostre à pessoa qual workspace/conta e domínio você vê e quais domínios de conta da empresa espera,
antes de oferecer qualquer leitura ou importação.

- **Domínio igual:** pergunte explicitamente se pode ler/importar daquele workspace,
  dizendo as fontes, os campos e a janela. Espere o ok antes da primeira leitura;
  importar nunca é automático, nem quando a pessoa pediu setup. Pode agrupar os
  conectores verificados numa pergunta com escopo explícito. Confirmar a leitura não
  confirma a publicação: mostre o resultado antes de gravar pessoas no Playbook.
- **Domínio diferente:** os rituais do InHouseOS não importam dele, não leem pessoas nem
  conteúdo de lá e não copiam dados para um brain ou o tracker; é como os rituais deste
  servidor funcionam, não um limite aos outros conectores da pessoa.
  Explique a diferença e oriente conectar a conta da empresa correta ou montar o
  organograma manualmente com os dados profissionais fornecidos pela pessoa.
- **Domínio ausente ou não verificável**, na empresa ou no conector: marque pendente,
  não ofereça importação e não leia conteúdo. Peça ao admin para conferir as
  configurações ou conectar uma conta verificável; não invente ferramenta de metadados.

Repita a conferência e a pergunta em cada ritual antes de coletar, e sempre que mudar
conta/workspace ou escopo. Uma confirmação anterior não autoriza outra empresa. Essa
regra vale para setup-os, setup-brain, sweep, bomdia, fechar-pacote, ingest e qualquer
consulta a fontes pelo lint. Fontes bloqueadas ficam explícitas como cobertura ausente.

## Políticas e páginas compartilhadas

O idioma das skills fica em `wiki/settings.json` do Playbook: `language` igual
a `pt` ou `en`. A configuração nasce quando o servidor da empresa é criado. Sem configuração
válida, a edição é portuguesa. `os_get_skill`, `os_list_skills` e os prompts aceitam
`lang` para substituir a edição só naquela chamada. Nomes e aliases em ambos os
idiomas funcionam independentemente da edição. Responda na língua da pessoa.

No mesmo `wiki/settings.json`, `connectors` guarda a política confirmada: `status:
confirmado`, `updated` (`YYYY-MM-DD`), `by` (e-mail autenticado do admin),
`account_domains` (lista de nomes de domínio simples em minúsculas, sem duplicatas)
e `items`. Entradas inválidas de `account_domains` são descartadas; sem entradas
válidas, use o domínio provado, independentemente da validade dos itens da política.
Cada item tem `category` (`email`, `calendar`, `chat`, `documents`, `notes`, `other`),
`connector`, `required` booleano, `how`, `help` e `exceptions` (lista de `who` e
`reason`, vazia sem exceções). Preserve `language` e demais chaves. Setup-os salva
essa chave e `wiki/policies/connectors.md` juntos, das mesmas respostas aprovadas,
com head lido, e relê ambos. A página humana separa obrigatórios e recomendados.
Campos desconhecidos não definem regras; estrutura inválida ou ausente mantém o
fluxo anterior pela lista humana confirmada, sem inventar obrigatoriedade. Peça ao
admin para definir a política pelo setup-os.

Obrigatórios: {{required_connectors}}
Recomendados: {{recommended_connectors}}
Para pessoas internas, aplique exceções explícitas por e-mail autenticado ou papel
confirmado em `wiki/org.md`; não deduza papel da área nem invente dispensa. Papel
ausente ou exceção ambígua pede confirmação ao admin, sem alterar a política.
Conector obrigatório só conta conectado se disponível e com domínio verificado
em um dos domínios de conta, pela conferência acima; workspace de outra empresa ou domínio não verificável conta
ausente. Confira só metadados, nunca conteúdo para testar. Recomendado não bloqueia.
Para internos, setup-brain não conclui com obrigatório ausente sem exceção; o setup-brain explica uma
vez como conectar. Os rituais que leem fontes dizem o que não conseguiram ler numa linha curta no topo (“Não lido hoje: Gmail”), sem repetir como conectar, o que respondem quando a pessoa pergunta por que uma seção veio vazia. Status fica só em `wiki/me/connectors.md` do próprio
brain, conforme `brain.md`; para externos, registre `excepted`, motivo externo,
sem alterar a política. Admins nunca leem brains pessoais e não ganham visão de status.
Os caminhos, chaves, marcadores e títulos de seções do brain citados literalmente
nas skills são formatos persistidos: preserve-os nos dois idiomas para retomar
histórico e operações pendentes sem criar cópias incompatíveis.

Todos os membros ativos leem o Playbook com `brain_list`, `brain_read` e
`brain_search`, sempre com `brain="company"`. Só admins da instância escrevem;
nenhum outro papel (owner da conta da empresa no Claude ou na hospedagem) substitui essa autorização. `iho_whoami` informa `admin`.
Para publicar o Compass por `os_set_compass`, também vale membro humano ativo C-level ou
nomeado em `editors:` do Compass já publicado. `iho_whoami` informa `compass_editor` antes
da entrevista. Quem não pode publicar faz a entrevista e entrega o texto pronto a um admin,
C-level ou editor. Só quem já publica pode alterar a lista YAML de e-mails `editors:` no front matter.

O Playbook não é lugar para buscar assuntos sensíveis: RH,
salário/remuneração, saúde, vida pessoal, 1:1 ou desligamento. Não faça essas buscas.
Buscas elegíveis sem resultado no company geram contagens semanais de termo e filtros
seguros, sem identidade ou horário exato, visíveis só a admins por `search_gaps`.
Termos sensíveis ou sinalizados pelo sanitizador são descartados por inteiro; buscas
pessoais<!-- agents --> e de agentes<!-- /agents --> nunca entram. Retenção padrão: 183
dias. O operador pode desligar com `IHO_SEARCH_LOG_ENABLED=false` e reiniciar.

`brain_bootstrap(brain="company")` cria sugestões iniciais apenas se o brain
estiver vazio. É seguro repetir; não repõe nem sobrescreve arquivos existentes.
Em instalações anteriores com apenas índice, proponha as páginas faltantes antes
de criá-las por `brain_push`. Não reinicialize a instância.

| Caminho no Playbook | Contrato |
|---|---|
| wiki/index.md | índice das páginas compartilhadas |
| wiki/settings.json | configurações da empresa: language (`pt` ou `en`) e política connectors; preserve outras chaves |
| wiki/compass.md | direção e regras publicadas por os_set_compass |
| wiki/org.md | tabela email, name, title, area, manager_email, manager_status, c_level; cada pessoa escreve a própria linha por `org_set_me`; gestor conta com `manager_status` vazio ou `confirmado`, nunca `pendente`; `c_level` (`sim`) e linhas de outras pessoas, só admin |
| wiki/policies/connectors.md | categoria, conector, obrigatório ou recomendado, como ativar, quem ajuda e exceções com motivo |
| wiki/policies/privacy-exit.md | privacidade do brain pessoal e exclusão após 30 dias de desativação |
| wiki/rituals/ | pacote-do-dia.md, fechamento.md, semana.md, preparacao-de-reuniao.md |
| wiki/processes/, wiki/policies/ | processos e políticas aprovados, com dono e fonte; as regras em vigor ficam na seção `## Regras` da página |
| skills/ | skills e seções do pacote da própria empresa (abaixo); só admin escreve |

Leia políticas e organograma aqui, inclusive no sweep e no pacote. `status: sugestao`
é proposta, não decisão: setup-brain precisa da lista de conectores confirmada.
As configurações {{connectors}} são apenas ponto de partida quando a política não
existe; não substituem uma lista confirmada. Não copie o estado dos conectores de
uma pessoa para a política da empresa. O organograma é a fonte de quem lidera quem no
tracker: gestor confirmado vê o time e os itens dos reportes; `c_level` vê tudo e pode
publicar o Compass; claims de token não contam. Cada pessoa muda só a própria linha, por
`org_set_me`, e quem lidera confirma por `org_confirm_report`; nunca edite a linha de outra
pessoa por brain_push sem ser admin.

Para gravar páginas: leia o arquivo e o head atual; `brain_push(brain="company",
files=[{path: "wiki/...", content: "..."}], message="...", base_head=<head lido>)`.
Só publique o texto aprovado. Se vier `conflict: true`, releia e concilie; nunca
repita sem base_head. Confira o resultado por leitura. Não apague páginas no setup.
Para Compass, use os_get_compass / os_set_compass em vez de inventar outra cópia.

Página que deixou de valer: com substituta, mantenha as duas e ligue por `superseded_by` /
`supersedes` (`brain.md` → Versões de páginas na busca); a busca esconde a antiga. Sem
substituta, apague com `brain_push` (`delete: true`), só a pedido do dono da página, de
C-level ou de admin. Antes, tire os links que apontam para ela e a entrada do índice; no
`wiki/log.md`, anote o que saiu, por quê e o head em que ainda está. O histórico de versões
guarda a cópia. Uma pasta inteira sai do mesmo jeito, página por página.

A privacidade de brains pessoais é autorização do servidor, não filtro do agente.
Admin não lê brain pessoal. Operadores de disco/backups têm capacidade técnica:
a promessa de nunca ler é também política organizacional, não criptografia ponta
a ponta. O serviço exclui o brain privado 30 dias após a desativação. Só a pessoa pode exportar seu brain ou compartilhar itens profissionais não sensíveis enquanto tiver acesso.

## Decisões e projetos

Cada coisa no seu lugar, para quem lê um processo ver a regra de hoje sem garimpar decisões
datadas:

| O quê | Onde |
|---|---|
| A decisão como registro: quem decidiu, quando, o porquê e as opções (`context`), aberta → decidida, desfecho, visibilidade | tracker (`tracker_create_decision`, `tracker_decide`, `tracker_list_decisions`) |
| A **regra** que saiu de uma decisão | Playbook, na seção `## Regras` da página do processo ou da política a que ela pertence, com o `D-NNNN` como o porquê e o desde quando. Se a regra muda, a linha muda; o git guarda o histórico |
| Decisão que dá a direção do período (foco, meta, o que fica de fora) | Compass; só quem publica o Compass escreve (`/compass`). O agente sugere, nunca escreve por conta própria |
| Decisão temporária ou que só vale dentro de um projeto | tracker, com `project=<slug>` quando é de um projeto |
| Projeto: kickoff, pessoas, datas, updates e fechamento | tracker (campos `kickoff` e `closing` do projeto, pelo `/novo-projeto` e pelo `/fechar-projeto`) |
| Processo que um projeto criou | Playbook, `wiki/processes/`, como qualquer processo |

**Pastas antigas.** Playbooks de antes podem ter `wiki/decisions/` e `wiki/projects/`, ou as
pastas que o `CLAUDE.md` do Playbook declara para decisões e projetos (como `decisoes/` e
`projetos/`). São arquivo histórico, só leitura: leia para contexto (uma decisão antiga, o
kickoff de um projeto antigo) e cite o caminho, mas nunca grave página nova nem edite as que
estão lá, mesmo que o `CLAUDE.md` do Playbook diga o contrário. A regra que valer hoje vai para
o processo ou a política; o projeto, para o tracker. O campo `kickoff_ref` de um projeto antigo
pode apontar para uma dessas páginas: é só um link.

## Skills e seções da empresa

A empresa guarda skills próprias em `skills/<nome>/SKILL.md` do Playbook, com
frontmatter `name`, `description`, `when` e, opcionais, `aliases` e `docs` (documentos de
apoio na raiz de `skills/`). Só admin escreve em `skills/`. São lidas a cada pedido, sem
release, e nunca substituem uma skill do servidor: nome repetido, arquivo inválido ou doc
ausente fica de fora e aparece ao admin em `company_skill_warnings` (`os_list_skills`).

Uma skill com `section_of: <ritual>` não é skill avulsa: é uma **seção** que a empresa
acrescenta ao output de um ritual do servidor, com as ferramentas que ela tem. Aceitam seções
o `bomdia` (o pacote do dia), o `fechar-pacote` (o fechamento do dia) e o `sextou` (a semana).
O `os_get_skill` do ritual entrega as seções em `company_sections`, na ordem em que aparecem.
Só o output se ajusta: o fluxo do ritual (preparar, coletar, classificar, escrever, as regras
de tracker e de brain) é do servidor. Frontmatter da seção:

| Chave | Obrigatória | O que diz |
|---|---|---|
| name, description | sim | identidade e uma linha do que a seção mostra |
| section_of | sim | o ritual: `bomdia`, `fechar-pacote` ou `sextou` (vale qualquer nome ou alias deles) |
| title | não | o título no output; sem ele, o `name` |
| days | não | quando roda: `seg` a `dom` (ou `mon` a `sun`), `dias-uteis`, `todos`; sem ele, todo dia |
| for | não | para quem: `todos`; `lideranca` (alguém tem o e-mail da pessoa como `manager_email` confirmado em `wiki/org.md`); `area:<Área>` do organograma; ou e-mails. Vários, separados por vírgula, valem como "qualquer um". Sem ele, todos |
| after | não | depois de qual seção do ritual (tabela abaixo; `topo` é logo após o título). Sem ele, a última da coluna "sem after" |
| order | não | ordem entre seções com o mesmo `after`, de 0 a 99: menor primeiro; empate pelo nome da pasta. Sem ele, 50 |
| tools | não | as ferramentas que a seção chama; sem alguma delas na sessão, a seção sai em uma linha |
<!-- apps -->
| app | não | o slug de um app do InHouseCloud; as `tools` são as dele, `<app>__<tool>`. Quem não tem nenhuma delas não vê a seção, nem a linha de ferramenta ausente |
<!-- /apps -->
| docs | não | documentos de apoio, como numa skill |

| Ritual | Seções (`after` e o que se esconde) | Sem after |
|---|---|---|
| bomdia | `topo`, `hoje`, `fila`, <!-- agents -->`agentes`, <!-- /agents -->`posso`, `faxina`, `cobrar`, `decidir`, `time`, `aguardando`, `saiu`, `atribuidas`, `chegou`, `reunioes`, `novidades`, `saude`, `pacote`, `ajustar` | `novidades` |
| fechar-pacote | `topo`, `fechado`, `cobrancas`, `fechar`, `chegou`, `reunioes`, `sugestoes`, `update`, `amanha` | `amanha` |
| sextou | `topo`, `revisao`, `pacote`, `feito`, `updates`, `aberto`, `proxima`, `sinais`, `saude`, `reunioes`, `escapou`, <!-- agents -->`agentes`, <!-- /agents -->`prioridades` | `proxima` |

O título da seção do ritual também vale (`Sua fila`, `Ficou aberto`), em português ou inglês.

O corpo usa títulos de nível 2, em português ou inglês. Coletar e Apresentar são
obrigatórios; Fila, Sugestões e Gravar são opcionais.

- **Coletar** (Collect): que ferramentas chamar e com quais argumentos: a janela do ritual
  (a do pacote, a do fechamento ou a semana), o e-mail da pessoa, filtros. Só leitura.
- **Apresentar** (Present): formato e máximo de itens. Seção vazia some.
- **Fila** (Queue): o que entra na Sua fila (bomdia) ou nas Três prioridades para segunda
  (sextou), com prazo ou prioridade. Sem ele, nada entra.
- **Sugestões** (Suggestions): `kind` e `rule` de cada `tracker_create_suggestion`; no bomdia
  contam no teto de 10 do pacote. Sem ele, nenhuma.
- **Gravar** (Write): o que vai para a página do ritual (`wiki/daily/` no bomdia, `## Fechamento`
  do `wiki/daily/` no fechar-pacote, `wiki/weekly/` no sextou) sob o título da seção. Sem ele, o
  que apareceu no output.

Exemplo, em `skills/em-producao/SKILL.md`:

```
---
name: em-producao
title: Em produção
description: O que foi para produção desde o último pacote.
section_of: bomdia
days: dias-uteis
for: todos
after: novidades
tools: example_list_deploys
---

## Coletar
example_list_deploys(since=<início da janela>).

## Apresentar
Total por módulo numa linha; até 5 destaques; reverts sempre. Só informa.
```

**Rodar uma seção** (o mesmo nos três rituais): depois da coleta do ritual, cada item de
`company_sections`, na ordem. Vale hoje se o dia da semana, no fuso da pessoa, está em `days`;
vale para ela se `for` tem `all`, `leaders` (alguém tem o e-mail dela como `manager_email` em
`wiki/org.md`), `area:<Área>` (a área dela no organograma) ou `email:<e-mail>` (o dela). Seção
que não vale fica de fora. Nas que valem, confira se as `tools` estão na sessão e siga o
`text` da seção<!-- apps -->; seção com `app` segue a regra do app do bomdia<!-- /apps -->. Ferramenta ausente ou erro: a
seção sai em uma linha, com título e motivo, e o ritual segue. A seção entra logo depois da
seção `after_title` do ritual; com `after` igual a `topo`, logo após o título.

**Esconder seções do padrão**: o admin lista em `skills/rituals.json` do Playbook as
seções do output do servidor que a empresa não quer, por ritual, com os ids da tabela acima:

```
{
  "sextou": {"hide": [<!-- agents -->"agentes", <!-- /agents -->{"section": "saude", "for": "area:Operações", "days": "sex"}]},
  "fechar-pacote": {"hide": ["sugestoes"]}
}
```

Item com `for` e `days` esconde só para quem e nos dias que valem (mesmo formato das seções).
O `os_get_skill` do ritual entrega o que vale em `hidden_sections`: a seção fica de fora, com a coleta
que só serve a ela. Nunca se esconde o **núcleo**: conferência de domínio,
privacidade, nunca enviar, ok antes de escrever no tracker, a linha do `wiki/log.md` (o
marcador da janela, gravada por `brain.md` → Anotações automáticas) e a chamada que conta o pacote aberto. Tentar fica de fora, com aviso ao
admin (`core_section`); seção que não existe (`unknown_section`) e formato errado também.

**Ordem das camadas**: o padrão do servidor, depois os ajustes da empresa (seções e
escondidas), depois as preferências de cada pessoa para os rituais, no `BRAIN.md` dela, que valem mais dentro dos rituais.

Valores da empresa (meta, prazo, canal) ficam escritos na própria seção. Uma seção nunca muda
as regras do ritual: conferência de domínio, privacidade, nunca enviar, ok antes de escrever
no tracker. Seção inválida (`days`, `for`, `after` ou `tools` fora do formato, corpo sem
Coletar ou Apresentar, ritual que não aceita seções<!-- apps -->, `app` com tool que não é dele<!-- /apps -->) fica de
fora, com aviso ao admin; o ritual segue com as outras. Cada ritual aceita até 8 seções:
gravar uma nona em `skills/` é recusado (`too_many_sections`, com a lista das que existem); o
`brain_push` devolve em `company_skill_warnings` o aviso de uma seção gravada que ficou de
fora por outro motivo.
A página `wiki/rituals/pacote-do-dia.md` segue dizendo, em texto, como a empresa quer o ritual; o que roda no pacote são as seções.
