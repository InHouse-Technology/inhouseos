---
name: setup-brain
description: Onboarding pessoal: confere conectores da empresa, cria o brain privado no servidor (trazendo o second brain que a pessoa já tem, se houver), roda o primeiro sweep e abre o primeiro pacote do dia nesta conversa.
when: a pessoa pede "configurar meu brain", "começar no InHouseOS", "setup-brain", ou digita /setup-brain
aliases: setup, configurar-meu-brain
docs: company.md, brain.md, tracker.md, compass.md, armadilhas.md, agendar-pacote.md
---

# /setup-brain

Responda no idioma da pessoa. Leia os `docs` desta skill e os de `docs_to_fetch` (um por um, `os_get_skill` com `doc`).
O onboarding funciona sem terminal. Se veio do setup-os,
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
  promove itens profissionais não sensíveis, um a um.
- **O que o agente anota sozinho, ligado por padrão (ela desliga quando quiser):** nas conversas sobre o trabalho, uma
  linha por resultado (decisão, pedido, promessa, prazo, fato, entrega com link) no rascunho do
  dia, `raw/sessoes/AAAA-MM-DD.md`, só por acréscimo, dizendo no fim da resposta o que anotou; e,
  nos rituais, a memória curta `wiki/memory.md` (como ela trabalha, o que está em jogo,
  projetos, pendências, com quem fala) e as páginas dos rituais (páginas de reunião com a cópia
  das notas, a página do dia e da semana, a página de status dos conectores dela, as linhas do
  log), gravadas sem pedir o ok a cada vez.
  Cada conversa também vira uma sessão no brain dela, com título, estado e tags.
  Se ela desligar, o agente não oferece a cada conversa e só anota quando ela pedir, e os rituais
  mostram o que gravariam e só gravam com o ok dela. Ela muda de ideia quando quiser.
- **Como apagar:** a qualquer momento ela pede ao agente para apagar uma página ou uma
  fonte; o arquivo sai do brain, e o histórico de versões do brain guarda o anterior até
  o brain ser excluído. Quando ela sai da empresa e o acesso é desativado, o brain é
  apagado depois de 30 dias.

Pergunte se ela concorda em seguir assim. Só continue com um sim explícito. Responda às
dúvidas que aparecerem. Avise à parte, na mesma mensagem, que as anotações
automáticas estão ligadas e ofereça desligar: o sim ou o não dela vale; sem resposta, ficam
ligadas, e nenhum ritual pergunta de novo (`brain.md` → Anotações automáticas). Grave a resposta com
`brain_set_autosave` logo que o brain existir (passo 1). Se ela não concordar, pare sem criar o brain nem ler fontes e diga
que pode rodar /setup-brain quando quiser. Se o brain já existe e a página dela
(`wiki/people/<e-mail>.md`) já registra a concordância, lembre em uma linha o que
o InHouseOS guarda e siga sem perguntar de novo.

## Checagens em segundo plano

Confira o usuário autenticado com `iho_whoami` e o conector **{{connector_url}}**.
Use a identidade autenticada.<!-- agents --> Se for agente, oriente o fluxo do responsável.<!-- /agents -->
Leia `os_get_compass`, `wiki/org.md` e `wiki/policies/connectors.md` do Playbook.
Se faltar Compass ou política confirmada de conectores, indique que
um admin precisa concluir /setup-os antes do sweep. Faça estas checagens sem
perguntas de confirmação, salvo problema de acesso ou conta ambígua.

Siga as exclusões de buscas sensíveis no Playbook em `company.md`.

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
Depois `brain_me` (o que ela definiu, com as preferências para os rituais, que valem dentro
deles, lidas também do BRAIN.md, ou do CLAUDE.md num brain de antes), o wiki/index.md e o
fim do wiki/log.md. IDs OL-/D- antigos são de outro tracker; ficam como histórico e
não viram ações novas.

brain_status; se não existe, brain_bootstrap sem argumento brain (é o próprio).
Com o brain criado ou importado, grave a resposta sobre as anotações automáticas com
`brain_set_autosave(agree=...)` (passo 0); sem resposta, não grave nada (ficam ligadas).
Se já existe, retome: não reinicie nem sobrescreva. Leia `brain_me`, wiki/index.md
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
ou `excepted`, data da conferência e motivo da exceção quando houver, por `brain.md` →
Anotações automáticas (sem `autosave` `true`, mostre e grave com um sim). Para externos,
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
(`Concordância com o setup-brain: AAAA-MM-DD`). Mostre o que vai na página e grave com o ok
dela, como toda página fora do `autosave` (`brain.md` → Anotações automáticas). Leia antes
de editar e use base_head nas escritas; preserve regras e fontes já existentes.
Não armazene segredos nem detalhes sensíveis nessa página de identidade.
Preferência, estilo ou permissão que ela disser vai por `brain_set_me`, com o motivo; o texto
livre dela, em wiki/me/about.md.
Mostre a direção e régua do Compass em três linhas antes de priorizar.

## 3. Primeiro sweep, de verdade

Chame os_get_skill(name="sweep") e execute a skill recebida com a janela e fontes
confirmadas. Não apenas recomende /sweep. Siga a classificação, deduplicação e
confirmação antes de criar ações/decisões ou ingerir fontes. Pedido antigo só entra
se ainda estiver pendente e explícito; não invente pendências nem evidências.
Respeite exclusões em ## Fontes. Registre o resultado no log mesmo com zero achados, por
`brain.md` → Anotações automáticas.
Se não houver nenhuma fonte acessível, ofereça uma fonte profissional colada pela
pessoa; caso contrário registre a varredura impedida e o que falta, sem fingir coleta.

## 4. Primeiro pacote aberto nesta conversa

Em seguida chame os_get_skill(name="abrir-pacote") (alias de bomdia) e execute
integralmente. Não termine com "amanhã você roda". O pacote deve aparecer nesta
conversa: agenda disponível, fila priorizada, ofertas úteis e cobertura ausente.
A própria skill chama tracker_digest para registrar a abertura; não o chame antes
só para cadastrar a pessoa. Se o sweep acabou de atualizar o log, use seu resultado
na seção Chegou e não duplique ações nem faça outra coleta histórica completa.

Depois do pacote, escreva a primeira versão de `wiki/memory.md` (`brain.md` → Memória curta)
a partir do perfil e das regras do passo 2, do sweep e do pacote: como ela trabalha, o que
está em jogo, projetos, pendências quentes com id e com quem mais fala. Com brain importado,
leia antes o `wiki/overview.md` e o `wiki/memory.md` que vieram, se houver. Depois, `brain.md`
→ Anotações automáticas: com `autosave` `true`, grave e mostre o arquivo inteiro para ela
ajustar; sem ele, mostre o arquivo inteiro e só grave com um sim.

Confirme que o pacote foi apresentado, que a página wiki/daily/AAAA-MM-DD.md foi gravada ou
mostrada para o ok (`brain.md` → Anotações automáticas) e que tracker_digest respondeu. Anote no
wiki/log.md, pela mesma regra, a conclusão de setup, cobertura e pendências sem duplicar o
registro bomdia; com obrigatório aplicável ausente,
registre setup pendente. Só declare concluído com brain criado, sweep executado,
primeiro pacote aberto e, para internos, todos os obrigatórios conectados ou com exceção aplicável.
Com fonte recomendada ausente,
qualifique cobertura parcial; com sweep impedido ou tracker indisponível, informe
etapa pendente e como retomar. Termine com as ofertas do pacote e um bloco curto
“Seus rituais”, sem mandar a pessoa para um terminal:
- **/bomdia**: abre o pacote do dia (agenda, fila priorizada, o que chegou), quando ela pedir.
- **/fechar-pacote**: fecha o dia, registra o que andou e mostra o que vence amanhã.
- **/sextou**: fecha a semana.
- **/reuniao**: prepara uma reunião antes e ingere as notas depois.
Os rituais só rodam quando ela pede: pelo comando ou pelo nome junto com o InHouseOS, por
exemplo “rode o bomdia do InHouseOS”. Um cumprimento sozinho (“bom dia”) é só um cumprimento.
Feche o primeiro pacote com a oferta da rotina do pacote (seção 6) e o link do quadro do tracker (seção 7).
As perguntas de **Ajustar o pacote** do bomdia fecham a mensagem, depois do link: são a
última coisa que a pessoa lê.

Se o admin pedir para convidar o time (por exemplo depois do setup-os), use `tracker_create_action`
com `type="commitment"` e `waiting_on_email` do admin autenticado, sem duplicar
OL existente. No `context`, inclua **{{connector_url}}**
e a orientação de pedir `/setup-brain`. Envie convites apenas se o admin
executar a OL e aprovar a lista de destinatários.

## 5. Atalhos

Os atalhos são opcionais: todo ritual abre pelo nome.

## 6. Rotina do pacote

Uma vez, no fim do primeiro pacote: ofereça agendar a rotina que deixa o pacote pronto antes de ela
chegar, em uma linha. Com sim, siga `agendar-pacote.md` (em `docs` ou `docs_to_fetch`); com "agora não",
`os_tips(not_now="agendar-pacote")`. Horário do pacote: {{package_time}}; com "desligado", pule esta seção.

## 7. Link do tracker

Quadro do tracker no navegador: {{tracker_board}}
Com um endereço, passe esse link no fim do primeiro pacote, mesmo que o setup fique
pendente, e não repita depois dos atalhos: lá ela vê as ações, decisões, projetos e o time,
só leitura, entrando com a mesma conta da empresa. Sugira salvar nos favoritos. Com
"nenhum", a empresa não tem o quadro ligado: não mencione link nem invente endereço.
