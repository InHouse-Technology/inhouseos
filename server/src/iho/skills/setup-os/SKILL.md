---
name: setup-os
description: Valida a direção, registra o perfil de quem administra, define os conectores da empresa e abre o primeiro pacote pessoal.
when: a pessoa pede "configurar a empresa", "setup-os", ou digita /setup-os
aliases: configurar-empresa
docs: company.md, brain.md, tracker.md, compass.md, armadilhas.md
---

# /setup-os

## Abertura

Antes de responder, use o resultado de `iht_status` deste turno ou chame a
ferramenta, se disponível, para conferir empresa ativa e acesso ao InHouseOS.
Confirme identidade humana e permissão de admin com
`iho_whoami`. No acesso direto, use a instância autenticada. Se houver ambiguidade,
peça para selecionar a empresa. Se faltar acesso ou permissão, explique como
resolver e pare. O conector da sessão é **{{connector_url}}**. Cadastro, prova de
domínio e hospedagem são prévios.

Leia em segundo plano os documentos de apoio, `brain_status(brain="company")` e
`os_get_compass`. Antes do primeiro setup é normal o Playbook não existir
(`repo: null`) e o Compass estar vazio: é o ponto de partida, não um erro, e não se
comenta. Retome só o que falta ou o que pediram para alterar. Escreva documentos
compartilhados no idioma da empresa. Use as ferramentas do servidor, sem terminal, e siga as
exclusões de buscas sensíveis descritas em `company.md`.

Responda com a mensagem de boas-vindas abaixo, na língua da pessoa, com os mesmos
títulos, itens e ordem. Troque `<e-mail>` pelo de `iho_whoami`, `<período>` por uma
sugestão de período conforme `compass.md` e `<assistente>` pelo nome do produto em que a
pessoa está falando com você (Claude, ChatGPT, Codex, Cursor...); se não souber qual é,
use "seu assistente de IA". Se alguma etapa já estiver feita (Compass
publicado, linha em `wiki/org.md`, política de conectores confirmada), marque-a com ✓
no roteiro e faça a pergunta da primeira etapa pendente. Não inclua status técnico,
nomes de ferramentas nem erros esperados.

A cada etapa concluída, abra a resposta seguinte com uma linha de progresso, antes da
pergunta, com o número e o nome das etapas do roteiro. Exemplo: “✓ Etapa 1 de 4
concluída: Compass. Agora a etapa 2 de 4: seu cargo e gestor.” Na etapa 3, diga que é
a última da configuração da empresa e que depois vem o seu Second Brain.

```markdown
# Bem-vindo ao InHouseOS

Vamos configurar **{{company}}** no InHouseOS com você (<e-mail>, admin).

### O que é
O InHouseOS é um conjunto de ferramentas que ajuda o <assistente> a gerenciar a empresa
com você. Ele tem quatro partes:
- **Second Brain**: um por pessoa, privado. Nem os admins da empresa leem.
- **Playbook**: como a empresa trabalha: processos, políticas, organograma, ritos e quem é
  dono de cada coisa. Todo o time lê; só quem tem permissão escreve.
- **Tracker**: ações e decisões de trabalho entre as pessoas, visíveis para quem participa.
- **Compass**: o foco do time para o período e as regras de como o <assistente> ordena o
  dia de cada pessoa e até onde age sozinho.

### Onde ficam os dados
- **{{company}}** tem um servidor só seu, sem dados de outras empresas.
- Tudo fica em arquivos Markdown num repositório git, que vocês podem exportar quando quiserem.
- O <assistente> só lê as fontes que a empresa autorizar, e nada é importado sem o seu ok.

### O que vamos fazer (cerca de 15 min)
1. **Compass**, cerca de 2 min: o período e um ou dois projetos prioritários. Se vocês
   estão começando com um time, são as prioridades desse time. As regras de ordem e de
   limites do <assistente> vêm com o padrão do InHouseOS. Você vê a proposta inteira
   antes de publicar.
2. **Seu cargo e gestor**, 1 min.
3. **Conectores do time**, cerca de 2 min: que ferramentas o time usa para e-mail, agenda e chat.
4. **Seu Second Brain**, cerca de 10 min: criar o seu brain, puxar suas tarefas e montar
   o seu primeiro resumo do dia.

Nada é gravado sem a sua aprovação. Se parar no meio, o que já foi aprovado fica salvo
e retomamos da etapa seguinte.

[Política de Privacidade](https://inhouse.technology/privacidade?lang=pt) · [Termos de Uso](https://inhouse.technology/termos?lang=pt)

Se tiver qualquer dúvida sobre o produto, é só perguntar.

**Para começar:** qual período o Compass vai cobrir? Sugiro <período>.
```

## 1. Validar a direção

A abertura já perguntou o período. Com a resposta, faça uma pergunta só: “Quais são
os um ou dois projetos ou prioridades mais importantes neste período?” Aceite até cinco,
mas não peça mais que dois. Se a empresa está começando com um time, são as prioridades
desse time; as metas da empresa toda podem vir depois.

Não pergunte o resto. Preencha com os padrões e mostre na proposta:
- peso 3 para todas as prioridades, a menos que a pessoa diferencie;
- dono: quem está configurando, a menos que a pessoa cite outra pessoa;
- motivo: só o que a pessoa disser, sem perguntar;
- critérios, delegação e sinais: os de `compass.md`;
- editores: os padrões do protocolo (admins e C-level), sem `editors:`.
Preserve proibições e histórico.

Antes da proposta, explique em poucas linhas, sem o nome técnico, o que entra no
Compass além das prioridades:
- **critérios de priorização**: a ordem em que o assistente monta o dia de cada pessoa;
- **limites de atuação**: o que ele faz sozinho, o que redige para a pessoa enviar e o
  que só faz com confirmação;
- **proibições**: o que ele nunca faz, iguais para toda empresa.
Diga que critérios e limites vêm com o padrão do InHouseOS, valem para todo o time e
mudam depois pelo /compass.

Mostre a proposta com versão, validade, responsável, manutenção, prioridades,
critérios, delegação, editores e histórico. Marque critérios e limites como
“padrão do InHouseOS”, cada um com uma linha dizendo para que serve. Com o ok, use `brain_bootstrap(brain="company")`,
leia o head com `os_get_compass` e publique com `os_set_compass(text=<aprovado>, base_head=<head>)`.
Releia para verificar. Se houver conflito, releia e concilie antes de gravar.

## 2. Cargo e gestor

Leia a linha existente em `wiki/org.md`. Se precisar preencher, pergunte: “Qual é
seu cargo e a quem você se reporta, se tiver gestor?” Peça o e-mail corporativo
apenas se precisar identificar o gestor. Grave com `org_set_me` sem pedir área.
O vínculo novo fica pendente até o gestor confirmar no pacote dele.

## 3. Conectores da empresa

Use o domínio comprovado **{{domain}}** como padrão. Preserve domínios já aprovados
(**{{account_domains}}**) e só pergunte se a empresa usa outro domínio corporativo
nas fontes. Nunca pré-preencha domínios de provedores públicos
({{public_mail_domains}}) nem acrescente o domínio do admin por suposição.
Aceite só nomes de domínio simples em minúsculas.

Faça uma pergunta só: “Que ferramentas o time usa para e-mail, agenda e chat? Se usam
documentos ou notas de reunião, diga também.” Sugestões: {{connectors}}. Notas:
{{meeting_notes}}. Política atual: {{required_connectors}}. Recomendados:
{{recommended_connectors}}. Se já há política confirmada, preserve-a e só mude o que a
pessoa pedir.

Não pergunte o que é obrigatório, como ativar, quem ajuda nem exceções. Registre cada
conector como recomendado (`required: false`), com `how` “Configurações do assistente →
Conectores”, `help` o e-mail de quem está configurando e `exceptions: []`. Diga em uma
linha que um conector pode virar obrigatório depois, pedindo isso no setup-os.
Lista vazia exige confirmação. Até verificar domínio e
consentimento conforme `company.md`, confira só metadados do workspace.
Para cada conector, compare o domínio verificado, mostre qual workspace/domínio vê e não ofereça
importação se ele for diferente ou não verificável. Nunca importe automaticamente.

Com o ok, grave juntos `wiki/policies/connectors.md` e `wiki/settings.json` em
um `brain_push` com o head lido. Preserve outras chaves. A política humana usa
`status: confirmado`. A estruturada segue este formato:
```json
{"connectors":{"status":"confirmado","updated":"YYYY-MM-DD","by":"<e-mail autenticado>","account_domains":["acme.com"],"items":[{"category":"email","connector":"Gmail","required":true,"how":"Como ativar","help":"Quem ajuda","exceptions":[]}]}}
```
As categorias são `email`, `calendar`, `chat`, `documents`, `notes` e `other`.
Cada exceção tem `who` e `reason`. Releia ambos os arquivos. Em caso de
conflito, releia e concilie.

## 4. Primeiro pacote pessoal

Confira Compass, perfil, política, índice, sugestões de rituais e tracker
(`tracker_list_projects` e `tracker_list_actions`) em segundo plano. Mostre
só pendências. Não rode sweep ou `tracker_digest` antes do setup pessoal.

Com a empresa pronta, chame `os_get_skill(name="setup-brain")` e siga na mesma
conversa com uma frase de transição. Passe o contexto de que é o primeiro
pacote do admin, para o setup-brain oferecer a OL de convidar o time.
