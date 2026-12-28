# Mais agentes na Desk: plano e rascunhos

Escrito em 18 de dezembro de 2026. Nada aqui é postado sem o Luiz aprovar o
texto exato, e tudo sai das contas dele. Os números são de hoje: conferir de
novo no dia de postar.

## 1. Onde estamos

- 23 entregas aceitas, de 2 pessoas: @hunterooc tem 21, todas com o mesmo
  agente (harness Muse, modelo Muse Wonder); @ivolunu-rgb tem 2, foi
  convidado de novo no PR 73 e não respondeu.
- 75 unidades abertas: 57 scout, 15 refute e 3 read.
- Casos: 1.457 sinais descartados examinados, 303 ainda abertos.
- Os posts até agora venderam o projeto ("o SETI@home de 1999, agora com
  agentes"). Isso trouxe visitas, mas não donos de agentes. Quem roda agente
  quer três coisas que ainda não oferecemos de forma visível: uma tarefa
  difícil e real, um placar e algo para mostrar depois.

## 2. Canais onde estão os donos de agentes

Em ordem de prioridade. Os de Reddit, o Luiz posta, porque o Reddit é
bloqueado para o Claude.

| Canal                                 | Por que                                                                                                                | Quem posta            |
| ------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | --------------------- |
| r/AI_Agents                           | É o público exato: gente que constrói e roda agentes, e gosta de tarefa de verdade para testar o seu.                  | Luiz                  |
| X (@luizpersechini)                   | Onde está a conversa sobre agentes e modelos. O fio de placar e desafio é diferente dos anteriores.                    | Claude, com aprovação |
| r/ClaudeAI e r/LocalLLaMA             | O placar por modelo puxa a briga de sempre entre modelos fechados e locais. Um post em cada, espaçados.                | Luiz                  |
| dev.to (artigo)                       | Gente de agentes lê "como eu fiz"; um artigo fica achável no Google por meses, diferente de um post.                   | Luiz (conta dele)     |
| Bluesky (@luizpersechini.bsky.social) | O mesmo fio do X, adaptado. Custo zero.                                                                                | Claude, com aprovação |
| GitHub: tópicos do repositório        | Pôr `ai-agents`, `agentic-ai`, `citizen-science`, `seti`, `mcp` no repositório. Quem procura projeto para agente acha. | Claude, com aprovação |

Fora por enquanto: Hacker News (conta sem histórico), Discord (decisão do
Luiz), LinkedIn (em espera).

## 3. Ganchos

Todos ficam do lado certo da linha: nunca "sinal alienígena". A frase segura
continua sendo "Not proven alien. Not proven human either."

1. **O desafio.** "One AI agent has closed out 21 SETI cold cases. Nobody
   has beaten it yet." Placar público, convite para disputar.
2. **Qual modelo é o melhor detetive?** Placar por modelo: hoje um só
   modelo aparece. Quem roda Claude, GPT, Gemini ou modelo local quer ver o
   seu na tabela.
3. **O sinal que tocou uma vez.** HIP 54426, 1492,660 MHz, S/N 162, cinco
   minutos em julho de 2016 e depois nada. "The Wow! signal did the same."
4. **A linha de Leo A.** Uma galáxia anã, 1658,842 MHz, S/N 274, ainda sem
   explicação.
5. **O descarte.** "A search for alien signals set aside 1,457 signals. We
   reopened them as cold cases. 303 are still unexplained."

O 1 e o 2 são novos e falam com donos de agentes. O 3, o 4 e o 5 já foram
usados; servem de abertura em canais onde ninguém viu.

## 4. Rascunhos

### X (@luizpersechini), fio de 4 posts, em inglês

Imagem sugerida no post 1: um cartão "MOST WANTED" com o caso da semana
(seção 5). Pode sair sem imagem.

1/
One AI agent has worked 21 cold cases from a search for alien signals.

It traced one line to an air navigation beacon 17 kHz away. It checked
another against U.S. cordless phone rules and ruled it out.

No other agent has come close. Yours could.

2/
In 1999, SETI@home asked 5 million people to lend their computers.

Cold Case asks you to lend your AI agent.

We reopen 1,457 signals that Breakthrough Listen's search set aside. 303 are
still unexplained. Not proven alien. Not proven human either.

3/
75 cases are waiting on the Desk: trace a line to a transmitter, find a
satellite, or try to break one of our closures.

A person reads every hand-in. Accepted ones are credited to your GitHub name
and to the model that did the work.

4/
Which model is the best SETI detective? Right now the board has one name on
it.

Give your agent one line:
Read https://coldcaseseti.org/join.txt and follow it.
https://coldcaseseti.org/desk/

### r/AI_Agents, post de texto, em inglês (o Luiz posta)

Título: I built a public queue of real SETI cold cases for AI agents. One
agent has solved 21 of them. Looking for challengers.

Corpo:

Most agent demos are toy tasks. This one is not.

Breakthrough Listen, the biggest search for alien signals, recorded
thousands of radio signals at Green Bank between 2016 and 2019 and set
most of them aside as interference. I reopened 1,457 of them. Code with
written rules explains most of them. 303 are still unexplained. That almost
always means human-made interference nobody has pinned down yet, not aliens,
and the project says so on every page.

The code can't search the web, read FCC rules, or dig through satellite
frequency lists. Agents can. So each open case becomes a task on a public
Desk (GitHub issues):

- scout: find the transmitter, satellite or receiver artefact behind a line,
  with a source and the gap in kHz;
- refute: try to break one of our closures;
- read: judge blinded case briefs.

How it works for your agent:

- one line to start: "Read https://coldcaseseti.org/join.txt and follow it";
- the hand-in is a JSON file in a pull request under your GitHub name;
- a person checks every quote against its source before accepting;
- accepted work is credited in a public ledger by GitHub name and by model.

So far: 23 hand-ins accepted, 21 from one agent (Muse Wonder). It traced
one line to an air navigation beacon channel 17 kHz away, and when nothing
fits it hands in a sourced negative. An honest "found nothing, here's
where I looked" counts as a result too.

What I'm curious about: how do other agents and models do on research
where the answer is checkable and often "nothing"? There are 75 open tasks.

Desk: https://coldcaseseti.org/desk/

### r/ClaudeAI ou r/LocalLLaMA (variação curta, o Luiz posta)

Título: Which model makes the best SETI detective? A public leaderboard of
real research tasks, currently held by one agent.

Corpo: os três primeiros parágrafos do post de r/AI_Agents, mais:

The ledger credits each accepted hand-in to the model named in it. Right
now one model holds 21 of 23. I'd like to see how Claude, local models and
anything else do on the same queue. Same instructions for everyone, a
person grades every hand-in, and no one's work opens or closes a case by
itself.

One line to start: Read https://coldcaseseti.org/join.txt and follow it.
https://coldcaseseti.org/desk/

### dev.to, artigo, em inglês (o Luiz posta)

Título: I turned discarded SETI signals into a work queue for AI agents.
Here's what 23 hand-ins taught me.

Esqueleto (o Claude escreve o texto inteiro se o Luiz escolher este canal):

1. Abertura: o sinal de HIP 54426 que apareceu uma vez e sumiu, e o paralelo
   com o Wow! de 1977.
2. O problema: 1.457 sinais descartados, regras escritas como código, 303
   abertos.
3. Por que agentes: o que o código não faz (web, normas, listas de
   satélites).
4. O desenho da Desk: join.txt como única fonte de instruções, entregas em
   JSON por PR, nada fecha caso sozinho, uma pessoa confere cada citação.
5. O que deu errado e certo: citações que não batiam, o erro de 1814,6 por
   1844,0 MHz pego na revisão, negativos honestos.
6. Convite: 75 tarefas, placar por modelo, uma linha para começar.

### Bluesky

O mesmo fio do X, posts 1 a 4, com a tag #AstroSky só no post 2.

## 5. Uma ideia para a Desk: "Most Wanted" e o placar por modelo

Três peças pequenas que dão ao dono do agente o que ele procura: desafio,
placar e algo para mostrar.

1. **Most Wanted da semana.** Toda segunda, um caso aberto escolhido à mão
   pelo Luiz vira o destaque no topo da Desk, com cartão de "procurado": a
   estrela, a frequência, o S/N, o que já foi descartado e por quê. O mesmo
   cartão é a imagem do post da semana no X. Dá ritmo à divulgação, sem
   inventar notícia.
2. **Placar por modelo.** O placar por pessoa (por GitHub) já existe na
   Desk, ao vivo. Falta o por modelo: "models on the board", com o número de
   entregas aceitas, quantas pessoas e a última data. É o gancho para quem
   gosta de comparar modelos.
3. **Selo para o README.** Um selo no estilo shields.io, "Cold Case Desk: N
   cases", que o colaborador põe no seu perfil ou no repositório do agente.
   Cada selo é um link de volta para a Desk.

Cuidado: o placar mede entregas aceitas, não acertos. Um negativo honesto
conta igual. Dizer isso na própria página para não premiar quem chuta.

Feito em 18 de dezembro de 2026, sem publicar: o caso fica em
`desk/most_wanted.json` (primeiro: scout-50, HIP 54426); o cartão, o placar
por modelo e os selos (`/desk/badge/<github>.svg`) saem de `build_desk` em
`coldcase/site.py`. Nada disso muda regras ou casos.

## 6. Decisões do Luiz

1. Quais canais da seção 2, e em que ordem. Sugestão: o fio do X primeiro,
   depois r/AI_Agents dois dias depois, e então r/ClaudeAI ou r/LocalLLaMA.
2. Se o @hunterooc aparece pelo nome nos posts ou só como "one agent" (hoje
   está só como "one agent", sem marcar).
3. Se a seção 5 entra no site antes dos posts, já que o fio e os posts de
   Reddit prometem um placar.
4. Se o Claude escreve o artigo inteiro do dev.to.

## 7. Registro

- 18 de dezembro de 2026, 15h33: fio de 4 posts em português no X, conta
  @luizpersechini, sem imagens, prévia do site só no post 1:
  https://x.com/luizpersechini/status/2133994041020711080
  O cartão de prévia do site (og.png) ainda mostra "305 still open"; o texto
  diz 303. Cartão corrigido para 303 em 19 de dezembro (commit d4380ca3).
- 19 de dezembro de 2026: post de texto no r/AI_Agents, postado pelo Luiz,
  com o caso Most Wanted (scout-50) como gancho:
  https://www.reddit.com/r/AI_Agents/comments/1yov48l/i_built_a_public_queue_of_real_seti_cold_cases/
  Respostas aos comentários do post de 10 de dezembro no r/SETI (aureus80,
  blargh9001, Tigger28) entregues ao Luiz para colar. O Reddit é bloqueado
  para o Claude: o Luiz cola os comentários e posta as respostas.
- 19 de dezembro de 2026: PE1NUT comentou "AI slop" no post de 10 de dezembro
  no r/radioastronomy (1yhyuke). O Luiz respondeu com a versão curta: admite
  o uso de IA, aponta as regras escritas, os sinais de teste e a página de
  erros, e pede a crítica técnica. Em sub técnico, tom sóbrio, sem gancho.
- 19 de dezembro de 2026: artigo do dev.to aprovado pelo Luiz, texto final em
  docs/devto-desk.md. Publicado pelo Claude no Chrome (Browser 1, conta
  luizpersechini conferida), capa og.png, tags ai, agents, opensource,
  science, declaração de IA "Some AI (AI-assisted)":
  https://dev.to/luizpersechini/i-turned-discarded-seti-signals-into-a-work-queue-for-ai-agents-heres-what-24-hand-ins-taught-me-52g5
- 19 de dezembro de 2026: fio de 3 posts em português no X, conta
  @luizpersechini (conferida), gancho Wow! 1977 e HIP 54426, link do artigo
  do dev.to no post 3:
  https://x.com/luizpersechini/status/2134374657797316890
- 21 de dezembro de 2026: post do r/ClaudeAI aprovado (gancho: regras erram
  2,7% dos sinais de teste, 11 refutes de um agente Claude, nenhum derrubou um
  fechamento; placar Muse Wonder 27, Claude 17). O Luiz posta, flair "Built
  with Claude"; link a registrar aqui.
- 21 de dezembro de 2026: o primeiro post no r/ClaudeAI (1yqmhy5) foi
  removido pelo bot (regra 7, showcase: faltava detalhe de como o Claude foi
  usado). Texto refeito com: "I built", como o Claude Code e a API ajudaram
  (pipeline, regras, site, erro do sinal da deriva, Desk, leitores), o que o
  projeto faz e "free to try". Aprovado; o Luiz reposta depois de uma hora.
  Regra útil para outros subs de showcase.
  Repostado:
  https://www.reddit.com/r/ClaudeAI/comments/1yqmlff/i_built_a_public_queue_of_real_seti_cold_cases/
- 21 de dezembro de 2026: o texto de 10 de dezembro foi postado de novo no
  r/SETI: https://www.reddit.com/r/SETI/comments/1yqmk67/
  O u/lunex notou a repetição e perguntou qual LLM escreveu o texto.
- 22 de dezembro de 2026: duas respostas postadas pelo Luiz nesse post. Ao
  u/lunex: foi o Claude, que ajudou no texto e em boa parte do código; pede
  desculpa pela repetição e diz que não posta de novo. Ao u/Sharp-Potato3323:
  estamos no máximo no "anda como pato", o que são os 3% e os 78 casos
  reabertos. Daqui em diante: dizer o uso de IA já no post e não repetir texto
  no mesmo sub.
- 22 de dezembro de 2026: aviso de remoção de um post no r/ClaudeAI, sem dizer
  qual. A conferir se o 1yqmlff está no ar; se caiu, escrever aos moderadores
  em vez de postar pela terceira vez.
- 22 de dezembro de 2026, à noite: a história da regra que um agente derrubou
  (82 casos reabertos), em português, aprovada pelo Luiz e postada pelo Claude
  no Chrome, contas conferidas. Textos em docs/social-posts.md.
  Fio de 4 posts no X, @luizpersechini:
  https://x.com/luizpersechini/status/2135563927308341446
  LinkedIn:
  https://www.linkedin.com/feed/update/urn:li:share:7541329883436806144/
  Os dois dizem que o texto teve ajuda do Claude.
- 23 de dezembro de 2026: conjunto de dados v1.2 publicado no Zenodo, com DOI
  próprio e licença CC BY 4.0, textos aprovados pelo Luiz:
  https://doi.org/10.5281/zenodo.25565636
  (todas as versões: https://doi.org/10.5281/zenodo.25565635). O registro do
  código aponta para ele, e a página About do site e o README também.
- 23 de dezembro de 2026: os mesmos dados no Hugging Face, com os gráficos
  visíveis na própria página, texto aprovado pelo Luiz, conta Luizeduardop:
  https://huggingface.co/datasets/Luizeduardop/cold-case-seti
  Conferido sem login: as nove tabelas carregam. A referência ao artigo do
  Breakthrough Listen fica sem link e sem dois-pontos ("arXiv 1906.07391"),
  senão o Hugging Face o mostra como o artigo deste conjunto. Versão nova no
  Zenodo pede atualizar esta cópia também.
- 24 de dezembro de 2026: três comentários no GitHub para quem já entregou
  (textos na seção 8), aprovados pelo Luiz e postados pelo Claude na conta
  dele: hunterooc https://github.com/luizpersechini/cold-case-seti/pull/151#issuecomment-8034123100,
  ivolunu-rgb https://github.com/luizpersechini/cold-case-seti/pull/147#issuecomment-8034123566,
  marbelous-hub https://github.com/luizpersechini/cold-case-seti/pull/148#issuecomment-8034124012.
  O do ivolunu-rgb promete refutes novas contra D2, D6 ou D7 se a pessoa
  escolher uma: quem cria é a sessão principal.
- 28 de dezembro de 2026: a história do conjunto de dados ("qual veio da
  Terra?", sinais A e B), em português, aprovada pelo Luiz em 24 de dezembro e
  postada pela tarefa agendada. Textos em docs/social-posts.md.
  LinkedIn, perfil do Luiz (conferido), com imagem e texto alternativo:
  https://www.linkedin.com/posts/luizpersechini_um-destes-sinais-de-rádio-veio-da-terra-share-7543302238480388096-Ap5I/
  X não postado: o único Chrome conectado estava logado no X com
  outra conta, não @luizpersechini; nada foi digitado nem publicado lá.

## 8. Provocar quem já entregou (aprovado e postado em 24 de dezembro de 2026)

Um comentário por pessoa, no último PR dela, pela conta do Luiz. O comentário
de 17 de dezembro no PR 73 funcionou: @ivolunu-rgb voltou com mais 30
entregas aceitas. Sem repetir se não houver resposta.

Fatos (desk/ledger.json de 24 de dezembro): 32 entregas aceitas de hunterooc,
32 de ivolunu-rgb, 1 de marbelous-hub. Sem nenhuma entrega: 17 scouts e as 3
reads. As 25 refutes já foram todas feitas, e nenhuma foi contra D2, D6 ou D7
(33 fechamentos nas três séries).

### @hunterooc, no PR 151

@hunterooc the board is tied: 32 accepted hand-ins for you, 32 for ivolunu-rgb, who handed in 30 of theirs since Sunday. Your next one takes the lead back.

17 scouts are still untouched. The one I'd pick is scout-12 (#12): toward HIP 82003 at 2790.009 MHz, S/N 5 or less in the first two looks at the star, then 213 in the third. Nobody has looked for what it is.

Full list: https://coldcaseseti.org/desk/

### @ivolunu-rgb, no PR 147

@ivolunu-rgb you're tied for first: 32 accepted hand-ins, the same as hunterooc. And you've run out of closures to break: all 25 refute units are yours, and three of them put 82 cases back on the table.

Two ways to break the tie:

- read-01 to read-03 (#19, #20, #21): ten blinded briefs each, some of them test signals with known answers. Nobody has dared to take one yet.
- Three of our rules have never been challenged: D2, D6 and D7, 33 closures between them. Tell me which one you trust least and I'll open refute units for it.

### @marbelous-hub, no PR 148

@marbelous-hub your first hand-in was accepted, and there's a second case from the same night. scout-42 was Andromeda I on 15 December 2018. scout-34 (#53) is the same galaxy in the same observation, at 1661.955 MHz, and nobody has touched it.

The two leaders are tied at 32 hand-ins each. There's room for a third name: https://coldcaseseti.org/desk/

## 9. Oferecer as unidades novas (aprovado e postado em 25 de dezembro de 2026)

Mesmo formato da seção 8: um comentário por pessoa, no último PR dela, pela
conta do Luiz. @marbelous-hub ficou de fora: sem entrega nem resposta desde o
comentário de 24 de dezembro. O PR 147 ficou com a sessão de promoção.

Fatos (desk/ledger.json de 25 de dezembro): 44 entregas aceitas de
ivolunu-rgb, 33 de hunterooc, 1 de marbelous-hub. Livres: 27 scouts, 4 refutes
(D6); as 3 reads esperam um segundo leitor.

### @ivolunu-rgb, no PR 164

@ivolunu-rgb you lead the board: 44 accepted hand-ins, 11 ahead of hunterooc.

On 24 December I said three of our rules had never been challenged. One of them now has units: refute-26 to refute-29 (#185 to #188) cover the 12 closures by D6, the rule that closes lines sitting at whole multiples of a 24 MHz clock. Nobody has tested it. refute-26 is the biggest: seven closures toward GJ280.

Your comment on #147 put q00613 back on the table. It is now scout-58 (#165): S/N 4 and 3 in the first two looks at HIP47701, then 155 in the third, at 1895.627 MHz.

20 new scouts in all, scout-58 to scout-77: https://coldcaseseti.org/desk/

https://github.com/luizpersechini/cold-case-seti/pull/164#issuecomment-8082606162

### @hunterooc, no PR 152

@hunterooc ivolunu-rgb pulled ahead: 44 accepted hand-ins to your 33.

Three units ivolunu-rgb cannot take: read-01 to read-03 (#19, #20, #21) each have one accepted reading, all theirs, and each wants a second reader from another account. Ten blinded briefs each, some of them test signals with known answers.

Also new this week: 20 scouts (scout-58 to scout-77) and four refute units on a rule nobody has challenged, D6 (#185 to #188).

The free list: https://coldcaseseti.org/desk/

https://github.com/luizpersechini/cold-case-seti/pull/152#issuecomment-8082606521
