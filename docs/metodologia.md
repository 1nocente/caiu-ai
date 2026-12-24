# Metodologia

## A pergunta

Quando um serviço essencial não abre, o problema é do usuário, da
operadora ou do serviço? O Caiu Aí? responde com medição técnica
pública — não com contagem de reclamações.

## Sondagem

- 1 requisição GET por serviço por coleta agendada nominalmente a
  cada 30 minutos (GitHub Actions pode atrasar ou pular janela),
  User-Agent identificável
  (`CaiuAi-NOC/0.1 (+https://github.com/1nocente/caiu-ai; ...)`),
  timeout HTTP separado de 4 s para conectar + 8 s para ler,
  concorrência máxima de 6, corpo da página não é baixado. Cada lote
  recebe um `coleta_id` comum; cada thread reutiliza a própria
  `requests.Session` durante o lote.
- A verificação ao vivo do painel usa timeout de 2 s para conectar +
  4 s para ler, a mesma concorrência máxima de 6, retrato
  compartilhado por 5 minutos e cooldown de 60 segundos no botão
  manual.
- Mede: tempo de DNS, validade do certificado TLS (quando legível),
  status HTTP e latência total até a resposta. A URL final é gravada
  sem query/fragmento, para não versionar parâmetros de rastreio.
- Sem login, sem dado pessoal, sem contornar proteção anti-bot.

## Classificação de cada medição

| Status | Regra | Leitura |
| --- | --- | --- |
| operacional | HTTP 2xx/3xx em até 4 s | endpoint público respondeu |
| degradado | HTTP 2xx/3xx acima de 4 s, ou TLS expirado | respondeu, mas mal |
| fora_do_ar | HTTP 5xx, timeout ou recusa explícita de conexão | sinal forte de indisponibilidade do endpoint |
| bloqueado | HTTP 401/403/429 ou desafio anti-bot/verificação com HTTP 2xx/3xx | o serviço recusou a sondagem; **não é queda confirmada** |
| desconhecido | falha de DNS, TLS, proxy, conexão interrompida ou outro resultado ambíguo a partir do coletor | inconclusivo; um único coletor pode ser o problema, não o serviço; não vira verde nem vermelho |

## Degradação contra o próprio histórico

O status gravado `degradado` vem do limiar absoluto de 4 s ou de TLS
expirado. Além disso, a página Serviços mostra um diagnóstico contra
o baseline do próprio serviço: mediana + MAD (desvio absoluto
mediano), z robusto acima de 3,5 e variação mínima relevante. Esse
diagnóstico não reclassifica sozinho a medição, KPI, SLO ou
correlação. Exige no mínimo 8 amostras conclusivas; sem histórico,
não há veredito de anomalia.

## Incidentes

Um incidente abre após 2 medições conclusivas `fora_do_ar` do mesmo
serviço sem uma resposta válida entre elas (uma falha isolada pode
ser ruído da própria coleta) e fecha na primeira medição
`operacional`/`degradado`. `bloqueado` e `desconhecido` não abrem,
não fecham e não resetam a sequência; se só houver medições
inconclusivas depois da abertura, ou a última evidência conclusiva
ficar velha, o incidente permanece aberto como **sem recuperação
confirmada**. Ele nunca é fechado automaticamente sem uma resposta
válida; a interface mostra última evidência conclusiva e quantas
inconclusivas vieram depois da abertura.

## Disponibilidade, SLO e ranking

- **Disponibilidade temporal (principal):** janela deslizante de
  30 dias terminando na última coleta registrada (ou num instante
  explícito em testes/análises). Operacional/degradado é tempo no
  ar; fora_do_ar é tempo fora. Cada medição conclusiva cobre do seu
  instante até a próxima medição do serviço, com teto de 45 minutos.
  Depois do teto, o intervalo é tempo não observado.
- Bloqueado/desconhecido não é sucesso nem queda: encerra a cobertura
  da medição conclusiva anterior e entra como tempo inconclusivo/não
  observado. Gaps de coleta também são não observados.
- **Cobertura** = tempo conclusivo observado / duração da janela.
  A disponibilidade usa só o tempo observado no denominador; o SLO
  alvo é 99% desse tempo e o error budget temporal é calculado sobre
  ele. Cobertura abaixo de 80% é **provisória** e não recebe veredito
  de dentro/fora do SLO.
- **Disponibilidade por amostras (secundária):** medições no ar /
  medições conclusivas, sempre rotulada como por amostras.
- Ranking ordena por disponibilidade temporal, cobertura e latência
  mediana apenas de medições operacionais/degradadas.
- A página Visualização premium lê somente o histórico registrado,
  sem sondagem ao vivo. O gauge dela agrega o tempo observado de
  todos os serviços (cada segundo pesa igual; não é média simples de
  percentuais), mostra cobertura e marca leitura provisória quando
  aplicável. O heatmap agrupa por `coleta_id` (janela curta de 60
  segundos no histórico legado), e a latência histórica exclui
  bloqueado/desconhecido/fora do ar.

## Integridade e modo exemplo

- O modo exemplo só sai quando há uma coleta real completa dos 30
  serviços num mesmo `coleta_id` (ou janela legada curta de 60 s).
  Trinta linhas espalhadas não bastam.
- Na carga, o SHA-256 e a contagem do manifesto são validados.
  Divergência gera aviso e o histórico real não é tratado como
  confiável naquela carga. Linha JSONL inválida é ignorada, contada
  e reportada, sem derrubar o painel inteiro.

## Correlação

Degradações simultâneas (3+ serviços no mesmo `coleta_id`) são
exibidas como **hipótese** de causa comum por categoria. Para o
histórico anterior ao `coleta_id`, o agrupamento usa janela temporal
curta de 60 segundos. Provedor de nuvem/CDN não é afirmado sem
evidência verificável.

## Limites que fazem parte do método

- Homepage responder **não** prova que app, Pix, login ou transação
  funciona. É um sinal do endpoint público, não teste ponta a ponta.
- A coleta roda em nuvem fora do Brasil (GitHub Actions); latência
  absoluta não representa a experiência de um usuário brasileiro —
  por isso a degradação é relativa ao histórico do próprio serviço.
- Cron nominal de 30 min não é tempo real absoluto; pode atrasar
  ou pular janela, e esses gaps reduzem a cobertura temporal.
- Não é alerta oficial de nenhum serviço monitorado.
