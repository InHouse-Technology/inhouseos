---
name: preparar-pacote
description: Completa o pacote do dia antes da conversa. Roda sozinho, na rotina agendada da própria pessoa (de madrugada e nos check-ins), sem ninguém no chat. Lê todos os conectores que ela tem e grava no pacote que o servidor preparou o que chegou em cada fonte, com a hora da leitura ou a falha.
when: a rotina agendada da pessoa pede para preparar ou completar o pacote do dia, ou a pessoa digita /preparar-pacote
aliases: completar-pacote
docs: company.md, brain.md, armadilhas.md, tracker.md
---

# /preparar-pacote — Completar o pacote do dia

Você roda sozinho, na rotina agendada da pessoa, sem ninguém no chat. Não pergunte nada, não
mande nada para ninguém, não escreva no tracker e nada sai da empresa: você lê as fontes dela e
grava só no brain dela. O servidor do InHouseOS já preparou a parte dele (tracker, Compass,
sessões); você completa com o que só os conectores dela sabem. O `/bomdia` lê o resultado quando
ela abrir o pacote.

Os documentos de apoio vêm em `docs` do `os_get_skill`; os que não couberam, em `docs_to_fetch`:
busque cada um com `os_get_skill` e `doc`. Siga a conferência de domínio de `company.md` (aqui
sem perguntar: o que não dá para conferir não se lê) e leia `armadilhas.md` antes de gravar. Aqui
o tracker só se lê, pelo servidor; `tracker.md` fica para o `/bomdia`.

1. **Quem e se grava.** `iho_whoami`. Com `autosave` `false`, pare sem escrever nada: o pacote
   dela fica no servidor, fora do brain, e o `/bomdia` coleta na hora.
2. **O pacote de hoje.** `brain_read(path="wiki/daily/AAAA-MM-DD-pacote.md")`, com a data de
   hoje. Não existe: o servidor ainda não preparou o de hoje (fim de semana, feriado ou antes da
   hora); pare sem criar outro arquivo. Guarde o `head`.
3. **Janela de cada fonte**: desde a hora da última leitura dela em `## Fontes` do pacote de
   hoje; sem leitura hoje, desde a linha `## [AAAA-MM-DD] bomdia` mais recente de `wiki/log.md`
   (`brain_read(path="wiki/log.md", offset=-10)`); sem ela, as últimas 24 horas.
4. **Fontes**: todo conector desta sessão que traga trabalho da pessoa, não só chat e e-mail:
   agenda, arquivos, gestor de tarefas, central de atendimento, CRM, banco de dados ou qualquer
   outro MCP. Antes de ler cada um, compare o domínio do workspace ou da conta com {{account_domains}}; diferente ou
   impossível de verificar, não leia: vira falha ("domínio não verificado"). Só leitura: nunca
   envie, responda, marque como lido nem mude nada na fonte. Este conector (InHouseOS) não conta
   como fonte.
5. **O que entra**, até 8 linhas por fonte, da mais importante para a menos: pedido ou pergunta
   para a pessoa ainda sem resposta; promessa dela com prazo ou destinatário; decisão tomada;
   prazo novo ou mudado; reunião de hoje ou de amanhã, com quem participa; item que mudou de estado
   (ticket, issue, negócio, alerta). Cada linha com o permalink da fonte, ou o nome dela quando não
   houver link (`brain.md` → Fonte com link). Nada sensível (RH, salário, saúde, vida pessoal, 1:1, desligamento): no máximo
   "1 item sensível, ver na fonte".
6. **Gravar**, só dentro de `## Fontes`, uma subseção por fonte, com a hora no formato das seções
   do servidor:
   - `### <Fonte> — lida às HH:MM` e as linhas; sem novidade, a mesma linha e `_Nada novo._`;
   - `### <Fonte> — falhou às HH:MM: <motivo curto>` quando a leitura falhou ou foi bloqueada.
     Falha nunca some em silêncio: ela fica até uma leitura boa trocá-la.

   A subseção de uma fonte que já está lá é trocada pela nova; a primeira vez, o texto de espera
   de `## Fontes` sai. Nunca mexa nas seções do servidor nem no resto do arquivo. `brain_edit`
   com o `head` lido; conflito, releia e tente uma vez mais.
7. **Fim.** Não abra sessão, não leia o mapa, não anote em `raw/sessoes/` e não escreva em
   `wiki/log.md`: isso é do `/bomdia`, com a pessoa. Termine com uma linha: fontes lidas, falhas
   e quantos itens entraram.
