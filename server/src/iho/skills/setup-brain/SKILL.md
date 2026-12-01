---
name: setup-brain
description: Onboarding pessoal: confere conectores da empresa, cria o brain privado no servidor (trazendo o second brain que a pessoa já tem, se houver), roda o primeiro sweep e abre o primeiro pacote do dia nesta conversa.
when: a pessoa pede "configurar meu brain", "começar no InHouseOS", "setup-brain", ou digita /setup-brain
aliases: setup, configurar-meu-brain
docs: company.md, brain.md, tracker.md, compass.md, armadilhas.md
---

# /setup-brain

Responda no idioma da pessoa. O onboarding funciona sem terminal. Se veio do setup-os,
faça uma transição curta para o brain privado, mas mostre a explicação abaixo e peça a
concordância do mesmo jeito. Explique que vai criar ou importar o brain, confirmar as
fontes do primeiro sweep e abrir o pacote nesta conversa.

## 0. O que o InHouseOS faz, e a concordância

Antes de ler qualquer fonte ou escrever no brain, explique em linguagem simples, em
poucas linhas:
- **O que o agente lê:** só os conectores que a pessoa escolher nesta conversa. Os que
  a empresa exige ou recomenda aparecem como sugestão, e ela pode excluir canais, DMs e
  reuniões.
- **O que fica guardado e onde:** um brain privado dela, na instância do InHouseOS da
  empresa: a cópia das fontes que ela aprovar (raw/) e as páginas que o agente escreve a
  partir delas (wiki/). O tracker (ações, decisões, projetos) é da empresa; o brain não.
- **O que o agente não guarda:** dados de terceiros sobre saúde, filhos ou dependentes,
  religião, vida sexual, sindicato, biometria e finanças pessoais (regras em brain.md).
  1:1, RH e remuneração ficam marcados como sensíveis e nunca sobem para a empresa.
- **Quem vê:** ninguém da empresa, nem os admins, pelo serviço. Só ela baixa o brain ou
  promove itens profissionais não sensíveis, um a um. No InHouseOS hospedado pelo
  inhouse.technology, a equipe do inhouse.technology tem acesso técnico à máquina e aos backups, só para
  suporte a pedido da empresa, segurança ou exigência legal, e cada acesso fica
  registrado para os admins (Termos de Uso, 8.3).
- **Como apagar:** a qualquer momento ela pede ao agente para apagar uma página ou uma
  fonte; o arquivo sai do brain, e o histórico de versões do brain guarda o anterior até
  o brain ser excluído. Quando ela sai da empresa e o acesso é desativado, o brain é
  apagado depois de 30 dias.
Inclua a [Política de Privacidade](https://inhouse.technology/privacidade?lang=pt)
e os [Termos de Uso](https://inhouse.technology/termos?lang=pt).

Pergunte se ela concorda em seguir assim. Só continue com um sim explícito. Responda às
dúvidas que aparecerem. Se ela não concordar, pare sem criar o brain nem ler fontes e diga
que pode rodar /setup-brain quando quiser. Se o brain já existe e a página dela
(`wiki/people/<e-mail>.md`) já registra a concordância, lembre em uma linha o que
o InHouseOS guarda e siga sem perguntar de novo.

## Checagens em segundo plano

Confira o usuário autenticado com `iho_whoami` e o conector **{{connector_url}}**.
Use a identidade autenticada. Se for agente, oriente o fluxo do responsável.
Leia `os_get_compass`, `wiki/org.md` e `wiki/policies/connectors.md` do Playbook.
Se faltar Compass ou política confirmada de conectores, indique que
um admin precisa concluir /setup-os antes do sweep. Faça estas checagens sem
perguntas de confirmação, salvo problema de acesso ou conta ambígua.

Siga as exclusões de buscas sensíveis no Playbook em `company.md`.

### InHouseCloud (apps da empresa)

Se a sessão expõe `iht_status` e ele mostra `instances.ihc` com endereço, a empresa
tem o InHouseCloud. Confira duas coisas, sem perguntas:
- O MCP do InHouseCloud responde: chame `ihc_list_tools`. Se falhar, diga que os apps
  da empresa ainda não respondem por este cliente e que um admin pode rodar `iht_doctor`.
  Não bloqueie o setup.
- A conta da pessoa na máquina: `instances.ihc.member`. Com `ready`, ela já pode receber
  permissão nos apps e aprovar mudanças. Com `pending`, o cadastro acabou de ser pedido
  e roda em segundo plano: chame `iht_status` de novo no fim do setup. Se continuar
  `pending`, diga que termina sozinho em alguns minutos. Nunca peça para abrir o portal.
  Sem o campo `member`, não há o que conferir.

Registre em `wiki/me/connectors.md` o InHouseCloud como `connected` (MCP respondeu e
conta `ready`) ou `missing` com o motivo, junto com os outros conectores.

Obrigatórios da empresa: {{required_connectors}}
Recomendados: {{recommended_connectors}}
Domínio do e-mail autenticado fora de {{account_domains}}: pessoa externa, obrigatórios viram recomendações sem bloquear setup nem cobrar no pacote; nunca importe fontes da empresa pelas contas próprias dela.
Para pessoas internas, compare os obrigatórios com ferramentas que a sessão realmente expõe. Aplique só
exceções explícitas da política: e-mail autenticado ou papel confirmado em
`wiki/org.md`. Não deduza papel nem invente dispensa; ambiguidade fica pendente com
o admin. Recomendados são ofertas, nunca bloqueiam. Sem política estruturada válida,
siga a lista humana confirmada como antes, sem inventar obrigatoriedade, e peça ao
admin para definir `connectors` pelo /setup-os. {{connectors}} é só sugestão inicial.

Para contar como conectado, cada obrigatório precisa estar disponível e passar a
conferência de domínio de `company.md`, somente com metadados. Workspace de outra empresa,
domínio diferente, ausente ou não verificável conta como `missing`, mesmo com a
ferramenta presente. Exceção aplicável conta como `excepted`, sem exigir conexão;
não autoriza ler outro workspace. Antes de descobrir fontes ou
confirmar acesso com leitura pequena, siga a conferência de domínio de `company.md`:
compare metadados do workspace/conta com {{account_domains}}, mostre qual workspace/domínio vê
e pergunte pelo escopo. Só leia após o ok com domínio verificado igual; com domínio
diferente ou não verificável, não ofereça importação nem leia pessoas ou conteúdo.
Nunca importe automaticamente. Sem ferramenta para verificar: marque
não verificável, não conectado por suposição. Diga exatamente qual conector falta,
como ativar e quem ajuda conforme a política: nas configurações de conectores do cliente que a pessoa usa (no Claude, Personalizar →
Conectores; no ChatGPT e no Codex, Configurações → Apps),
selecionar o serviço e autenticar com a própria conta da empresa;
nos planos de equipe, pedir ao admin para disponibilizar o conector se não aparecer.
Atualizar/reconectar e abrir sessão nova pode ser necessário para atualizar o catálogo.
Nunca pedir token, senha, CLI ou instalação local. O MCP do InHouseOS é indispensável.
Fonte ainda ausente fica pendente no brain pessoal; continue com o que está acessível
e deixe a cobertura parcial explícita. Para internos, não declare onboarding concluído enquanto
faltar conector obrigatório sem exceção. Termine o que puder, inclusive sweep e pacote.

## 1. Criar ou importar o brain

Pergunte se a pessoa já tem um second brain (de outro Company OS, Obsidian, pasta de
markdown, LLM wiki). Se não tem, siga para brain_status. Se tem, traga o que existe antes de
criar ou mexer no brain, e só grave com o ok dela:
- brain_import_link. Com pasta e terminal (Code/Cowork), gere fora da pasta um
  `git bundle create <tmp>/brain.bundle --all` (se a pasta tem git) ou um .zip dela, e
  envie com o curl do resultado. Sem shell (chat), passe o link: ela abre no navegador e
  envia o .zip da pasta (com a pasta .git, o histórico vem junto) ou o bundle; o
  "Download ZIP" de um servidor git serve, sem histórico. Nunca peça para colar o brain na conversa.
- brain_import_preview e mostre em poucas linhas: commits e período, arquivos por pasta,
  o que fica de fora e por quê (binário em raw/ não entra), páginas sensitive (continuam
  sensitive), páginas que ganham frontmatter, redações em raw/, conflitos (fica a versão
  atual) e entradas novas no índice. Pastas fora de raw/ e wiki/ (uma cópia antiga do
  tracker, scripts) entram, a menos que ela as exclua: refaça o preview com exclude.
- Com o ok explícito, brain_import_apply com import_id, o head do preview como base_head,
  o mesmo exclude e lang da pessoa. Se o brain mudou, refaça o preview. Nada importado
  sobe para o Playbook nem para o tracker.
Depois leia o CLAUDE.md, o wiki/index.md e o fim do wiki/log.md importados: as regras
pessoais dele valem. IDs OL-/D- antigos são de outro tracker; ficam como histórico e
não viram ações novas.

brain_status; se não existe, brain_bootstrap sem argumento brain (é o próprio).
Se já existe, retome: não reinicie nem sobrescreva. Leia CLAUDE.md, wiki/index.md
e wiki/log.md. O modelo tem raw/, wiki/ e classificação; não cria cópia do tracker.

Use o servidor para todas as leituras e escritas deste onboarding (brain_list,
brain_search, brain_read, brain_push, brain_append, brain_edit). Cada escrita já
persiste no servidor. Funciona igual sem pasta em chat, Cowork e Code na nuvem.
Se Code/Cowork já tem pasta de trabalho, confira pelas ferramentas de arquivos se há
alterações ainda não sincronizadas e concilie com o servidor antes de escrever. Sem
como conferir, não altere essa pasta; use o servidor e informe a pendência. Leia brain.md:
não misture versões locais com gravações do servidor. Termine salvando no servidor
e informe que a pasta deve ser atualizada antes de voltar ao fluxo local. Depois do
onboarding, quem já usa pasta segue o caminho de sync de brain.md; não é requisito
baixar nada nem executar comandos para terminar este setup.

Depois de criar ou retomar o brain, registre cada conector conferido em
`wiki/me/connectors.md`, conforme `brain.md`: conector, status `connected`, `missing`
ou `excepted`, data da conferência e motivo da exceção quando houver. Para externos,
use `excepted` com motivo externo, sem criar exceção na política. Leia antes,
grave com head lido e releia para verificar. Só metadados, nunca conteúdo de fontes,
senhas ou tokens. Essa página fica apenas no próprio brain; admins nunca leem brains
pessoais e não ganham visão administrativa de status.

## 2. Perfil, fontes e primeira janela

Leia a linha da pessoa em `wiki/org.md`. Se já tiver cargo, reaproveite o perfil.
Se precisar preencher, pergunte em uma frase qual o cargo e a quem se reporta,
se tiver gestor. Peça e-mail corporativo só para identificar o gestor e grave
com `org_set_me` sem pedir área. Se o gestor for novo, diga que o vínculo fica
pendente até ele confirmar no pacote dele. Preserve a área existente.
Para internos, descubra canais, documentos e reuniões pelos conectores disponíveis e proponha o
escopo; não ingira tudo silenciosamente. A pessoa pode excluir canais, DMs ou reuniões.

Confirme o escopo. A janela inicial são os últimos 7 dias, sem perguntar; se ela pedir, até 30.
Com brain importado, a janela começa na última operação do log importado (até 30 dias).
Se ele já tem página da pessoa com outro nome (ex.: wiki/people/ana.md), crie a de
e-mail com ## Fontes e um link para ela, sem renomear nem copiar o conteúdo.
Crie/atualize wiki/people/<e-mail>.md com title, visibility: private, seção ## Fontes
(fontes incluídas, exclusões explícitas, conectores pendentes), área e liderança
confirmadas. Registre ali a concordância do passo 0, com a data
(`Concordância com o setup-brain: AAAA-MM-DD`). Leia antes
de editar e use base_head nas escritas; preserve regras e fontes já existentes.
Não armazene segredos nem detalhes sensíveis nessa página de identidade.
Mostre a direção e régua do Compass em três linhas antes de priorizar.

## 3. Primeiro sweep, de verdade

Chame os_get_skill(name="sweep") e execute a skill recebida com a janela e fontes
confirmadas. Não apenas recomende /sweep. Siga a classificação, deduplicação e
confirmação antes de criar ações/decisões ou ingerir fontes. Pedido antigo só entra
se ainda estiver pendente e explícito; não invente pendências nem evidências.
Respeite exclusões em ## Fontes. Registre o resultado no log mesmo com zero achados.
Se não houver nenhuma fonte acessível, ofereça uma fonte profissional colada pela
pessoa; caso contrário registre a varredura impedida e o que falta, sem fingir coleta.

## 4. Primeiro pacote aberto nesta conversa

Em seguida chame os_get_skill(name="abrir-pacote") (alias de bomdia) e execute
integralmente. Não termine com "amanhã você roda". O pacote deve aparecer nesta
conversa: agenda disponível, fila priorizada, ofertas úteis e cobertura ausente.
A própria skill chama tracker_digest para registrar a abertura; não o chame antes
só para cadastrar a pessoa. Se o sweep acabou de atualizar o log, use seu resultado
na seção Chegou e não duplique ações nem faça outra coleta histórica completa.

Confirme que wiki/daily/AAAA-MM-DD.md existe no brain pessoal, que o pacote foi
apresentado e que tracker_digest respondeu. Anote no wiki/log.md a conclusão de
setup, cobertura e pendências sem duplicar o registro bomdia; com obrigatório aplicável ausente,
registre setup pendente. Só declare concluído com brain criado, sweep executado,
primeiro pacote aberto e, para internos, todos os obrigatórios conectados ou com exceção aplicável.
Com fonte recomendada ausente,
qualifique cobertura parcial; com sweep impedido ou tracker indisponível, informe
etapa pendente e como retomar. Termine com as ofertas do pacote e um bloco curto
“Seus rituais”, sem mandar a pessoa para um terminal:
- **bom dia**: abre o pacote do dia (agenda, fila priorizada, o que chegou). Todo dia de manhã.
- **boa noite**: fecha o dia, registra o que andou e mostra o que vence amanhã.
- **sextou**: fecha a semana.
- **reunião**: prepara uma reunião antes e ingere as notas depois.
Diga como chamar no assistente em que a pessoa está. No ChatGPT, pedir pelo nome junto com
o InHouseOS, por exemplo “rode o bomdia do InHouseOS”: um “bom dia” solto pode virar só um
cumprimento. No Claude e no Codex, a mesma frase, ou /bomdia depois de instalar os
atalhos (seção 5). Inclua a lista completa em [Comandos](https://inhouse.technology/docs/commands).
Feche o primeiro pacote com o link do quadro do tracker (seção 6).
As perguntas de **Ajustar o pacote** do bomdia fecham a mensagem, depois do link: são a
última coisa que a pessoa lê.

Se for o primeiro pacote do admin vindo do setup-os, proponha nele a OL
“Convidar o time para o InHouseOS”. Com o aceite, use `tracker_create_action`
com `type="commitment"` e `waiting_on_email` do admin autenticado, sem duplicar
OL existente. No `context`, inclua **{{connector_url}}**
e a orientação de pedir `/setup-brain`. Envie convites apenas se o admin
executar a OL e aprovar a lista de destinatários.

## 5. Atalhos

No ChatGPT não há pacote de atalhos: não ofereça atalhos, nem os do Claude ou do Codex.
Depois de mostrar o pacote, se a pessoa usa o Claude ou o Codex, ofereça “Adicionar todos os atalhos do InHouseOS”
uma vez. Inclua /bomdia, /boanoite, /sextou, /reuniao e os demais do pacote.
Com o aceite, passe o link e os passos nesta conversa, sem mandar para outra página. No Claude:
- Baixar o [pacote oficial de atalhos](https://inhouse.technology/plugins/inhouse-pt.zip)
  e enviar o .zip como veio, sem descompactar.
- Owner da organização no Claude envia uma vez para todos: Configurações da organização →
  Plugins e skills → Adicionar → Fazer upload de plugin, e marca como Obrigatório.
- Sem isso, cada pessoa envia para si: Personalização → Plugins → Adicionar → Fazer upload de plugin.
- Depois, digitar / no Claude mostra os atalhos. O conector continua necessário.
Use a edição em inglês (inhouse-en.zip) se a pessoa estiver falando em inglês. A instalação é
opcional e acontece no Claude. Só diga que está instalada após confirmação.
No Codex (app ou CLI), o pacote é outro. A pessoa roda num terminal, ou pede ao Codex para rodar:
```
curl -fsSL https://inhouse.technology/plugins/inhouse-codex-pt.zip -o /tmp/inhouse-codex.zip
unzip -o /tmp/inhouse-codex.zip -d ~/.inhouse
codex plugin marketplace add ~/.inhouse/inhouse-codex
codex plugin add inhouse@inhouse
```
Numa sessão nova, “bom dia”, “boa noite” e os demais gatilhos abrem os rituais. Use
inhouse-codex-en.zip se a pessoa estiver falando em inglês.

## 6. Link do tracker

Quadro do tracker no navegador: {{tracker_board}}
Com um endereço, passe esse link no fim do primeiro pacote, mesmo que o setup fique
pendente, e não repita depois dos atalhos: lá ela vê as ações, decisões, projetos e o time,
só leitura, entrando com a mesma conta da empresa. Sugira salvar nos favoritos. Com
"nenhum", a empresa não tem o quadro ligado: não mencione link nem invente endereço.
