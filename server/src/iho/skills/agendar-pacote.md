# Agendar a rotina do pacote do dia

A rotina roda o ritual `preparar-pacote` sozinha, sem ninguém no chat: lê as fontes da pessoa e
completa o pacote que o servidor do InHouseOS prepara em dia útil ({{company_timezone}}). O `/bomdia`
depois só busca o que mudou. Ela roda na conta da própria pessoa, com os conectores dela; nada sai da
empresa. Com o horário {{package_time}} igual a "desligado", o servidor não prepara pacote: não ofereça.

1. **Cliente.** Você sabe em qual cliente está; na dúvida, pergunte: Claude (app, web ou celular),
   Claude Code ou ChatGPT.
2. **Horário.** Sugira dias úteis às {{package_time}}, logo depois de o servidor preparar o pacote, e,
   se ela quiser, outro horário no começo da tarde. Antes da hora do servidor a rotina não acha o pacote
   e para sem gravar nada.
3. **O texto da rotina**, para criar ou colar, na língua da pessoa:
   > Prepare meu pacote do dia: no conector do InHouseOS, chame os_get_skill com name
   > "preparar-pacote" e siga os passos. Não pergunte nada a ninguém.
4. **Criar**, só com o ok dela, depois de mostrar nome, horário e texto:
   - **Claude** (planos pagos). Com uma ferramenta para agendar nesta conversa, crie com ela. Sem
     ferramenta, ela pede na própria conversa ("todo dia útil às {{package_time}}, " e o texto); o Claude
     mostra nome, horário e instruções e ela confirma em **Schedule**. Também dá pelo menu
     **Scheduled → New task**. Em Team e Enterprise, o owner precisa ter ligado o recurso. A rotina roda
     na nuvem e usa os conectores da conta: este, a agenda, o e-mail e o chat ligados, sem "sempre
     perguntar" nas leituras.
   - **Claude Code**. Com uma ferramenta para agendar nesta sessão, crie com ela. Sem ferramenta, na
     CLI, `/schedule` (precisa do login do claude.ai), ou no app, aba Code → **Scheduled**. A rotina na
     nuvem só enxerga os conectores da conta do claude.ai, não os de `claude mcp add`. A local do app só
     roda com ele aberto e o computador acordado.
   - **ChatGPT**. Ela pede na conversa ("todo dia útil às {{package_time}}, " e o texto) e o ChatGPT
     confirma; ou **Scheduled → New task**. Cada plano tem um limite de rotinas ativas (5 no Plus, 15 no
     Pro). A documentação não garante que a rotina use conectores próprios como este: se a primeira rodada
     não chegar ao InHouseOS, diga isso e não insista; o pacote do servidor continua e o `/bomdia` coleta
     o resto na hora.
5. **Conferir.** Peça para rodar uma vez agora e leia `## Fontes` do pacote de hoje
   (`wiki/daily/AAAA-MM-DD-pacote.md`): uma subseção por fonte, com a hora ou a falha. Vazia, diga o que
   faltou (conector desligado, aprovação pendente).
6. **Recusa.** "Agora não": `os_tips(not_now="agendar-pacote")` e não ofereça de novo.
