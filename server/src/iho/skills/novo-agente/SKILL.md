---
name: novo-agente
description: Cria um agente pessoal pela conversa. Entende o pedido que se repete, confere se já existe agente para ele, monta a definição (inputs, ferramentas, limites, ok do dono), publica com o ok da pessoa, oferece uma ação de teste e, se a rotina dos agentes dela não roda, oferece criá-la a cada 3 horas.
when: a pessoa diz "novo agente", "criar um agente", "quero um agente para…", ou digita /novo-agente; também quando o /sextou sugere um agente e ela aceita
aliases: criar-agente
docs: tracker.md, armadilhas.md
plan: agents
---

# /novo-agente

Um agente pessoal é um pedido que se repete, escrito como passo a passo, que roda com o acesso
do dono e sob a responsabilidade dele. Fica em `personal-agents/<e-mail>/<slug>.md` no Playbook.
Não tem identidade própria: as gravações saem no nome do dono.

Só com as tools `personal_agent_*`. Sem elas, diga que agentes pessoais não estão disponíveis
neste InHouseOS e pare.

## 1. Entender o pedido

Pergunte, uma coisa por vez, só o que ainda não estiver claro:

- **O pedido**: o que chega para a pessoa, de quem e com que frequência. Peça um exemplo real
  recente (link da thread, OL ou e-mail).
- **O resultado**: o que muda no mundo quando está feito, e como se confere que deu certo.
- **Os dados de entrada**: o que precisa vir no pedido para começar sem perguntar nada.

Antes de seguir, `personal_agent_list`: se já existe agente (dela ou de colega) com essa
`description`, mostre e sugira usar ou pedir ao dono, em vez de criar outro.

## 2. Montar a definição

- **`tools`**: os nomes exatos das ferramentas, que você enxerga nos conectores desta sessão.
  Separe leitura de gravação. Ferramenta que não existe não entra: diga o que faltaria.
- **Passos** no corpo, em ordem: resolver os dados (ids, nomes), ler o estado atual, **prévia**,
  **pedir o ok do dono**, **aplicar**, **conferir** e anotar na ação. A rotina procura esses
  pontos: até o ok ela prepara e propõe; depois do ok ela aplica e confere.
- **`limits`**: o alcance permitido (quais alvos, quais valores, quanto por vez) e o que nunca
  faz (apagar, mandar mensagem, mexer fora do alvo).
- **`approval`**: toda gravação pede o ok do dono. Mais autonomia vem depois, do histórico do
  agente (`personal_agent_usage`), não da conversa de criação.
- **`inputs`**: nome em minúsculas com `_`, descrição curta e `required: true` só no que
  impede começar.

O arquivo é Markdown com frontmatter YAML (`name` de 2 a 80 caracteres, `description` em uma linha
de até 300, `inputs`, `tools`, `limits`, `approval`; nenhuma outra chave) e um corpo não vazio com
os passos.

## 3. Publicar

Mostre a definição inteira e diga, em uma frase, que ela vai rodar com o acesso da pessoa e
sob a responsabilidade dela. **Só com o ok**, `personal_agent_save(slug, text)`. O slug é curto,
em minúsculas, com hífens. Se o servidor recusar, mostre o erro e corrija com ela.

## 4. Testar

Ofereça um teste pequeno com um caso real. Proponha o pronto e peça confirmação à pessoa
antes da execução. Só depois do ok abra a OL com
`tracker_create_action(waiting_on_email=<a pessoa>, personal_agent=<ref>, done_definition=<pronto confirmado>,
title=<o pedido em uma linha>, context=<os inputs que não cabem no título e o porquê>)`.
A próxima execução da rotina vai preparar a proposta e esperar o ok dela na tela da OL
(botão Aprovar) ou no chat.

## 5. A rotina

Os agentes rodam numa rotina da própria conta do Claude da pessoa: uma tarefa agendada que
busca `/meus-agentes` e trata todos os agentes dela. O InHouseOS não guarda credencial do
Claude e não dispara nada.

1. Veja em `personal_agent_usage` o `routine_last_run_at` dos agentes dela (`owner` igual ao
   e-mail dela; admin recebe os de todos). Se for de hoje ou do último dia útil, a rotina já
   roda: diga isso e termine.
2. Se não roda (vazio ou antigo), ofereça criar. A proposta padrão:
   - **nome**: `meus-agentes`;
   - **quando**: a cada 3 horas em dias úteis, no horário de trabalho (9h, 12h, 15h e 18h no fuso
     dela). Ela pode pedir a cada 2 horas ou outro horário. Cada execução abre uma sessão nova,
     curta quando não há nada a fazer;
   - **conectores**: só o do InHouseOS e os que as ferramentas dos agentes dela usam. O do
     InHouseOS é o conector desta sessão que tem `os_get_skill`. Use o nome que ele tem na conta
     dela, que pode ser um gateway da empresa e não o endereço {{connector_url}};
   - **o texto da tarefa**, que não muda quando a rotina muda. Troque `<conector>` pelo nome do
     conector do InHouseOS na conta dela:

     > Rotina meus agentes do InHouseOS. Ninguém está no chat. No conector do InHouseOS
     > (`<conector>`, o que tem a ferramenta os_get_skill), chame os_get_skill("meus-agentes")
     > e siga os passos que voltarem.
3. **Só com o ok**. Se o seu cliente tem ferramenta para agendar tarefas, crie você, convertendo
   os horários para o fuso que ela pede, e mostre o link da tarefa. Se não tem, entregue o texto
   acima e os horários para ela criar uma tarefa agendada na conta dela.
4. Para conferir sem esperar, ela pode rodar a tarefa uma vez agora. Depois disso,
   `routine_last_run_at` mostra a execução.

## 6. Fechar

Resuma em três linhas: o agente publicado (nome e ref), a ação de teste (se abriu) e a rotina
(já rodava, criada ou ficou com ela). Não precisa de `/promover`: o agente já está no Playbook.
