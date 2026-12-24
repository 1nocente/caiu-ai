# Metodologia

## A pergunta

Quando um serviço essencial não abre, o problema é do usuário, da
operadora ou do serviço? O Caiu Aí? responde com medição técnica
pública — não com contagem de reclamações.

## Sondagem

- 1 requisição GET por serviço por coleta, a cada 30 minutos
  (GitHub Actions), User-Agent identificável
  (`CaiuAi-NOC/0.1 (+https://github.com/1nocente/caiu-ai; ...)`),
  timeout de 12 s, concorrência máxima de 6, corpo da página não é
  baixado. Cada lote recebe um `coleta_id` comum.
- A verificação ao vivo do painel usa a mesma concorrência máxima,
  retrato compartilhado por 5 minutos e cooldown de 60 segundos no
  botão manual.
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
inconclusivas depois da abertura, o incidente permanece sem
confirmação de recuperação.

## Disponibilidade, SLO e ranking

- Disponibilidade = medições no ar (operacional + degradado) /
  medições conclusivas. Bloqueado/desconhecido sai do denominador e
  é reportado como inconclusiva.
- SLO alvo de 99% sobre amostras conclusivas; error budget restante
  mostra quanto do orçamento de erro ainda não foi consumido. Ainda
  não é uma janela mensal ponderada pelo tempo nem desconta
  intervalos sem coleta.
- Ranking ordena por disponibilidade e, em empate, latência mediana
  apenas de medições operacionais/degradadas.
- A página Visualização premium lê somente o histórico registrado,
  sem sondagem ao vivo. O gauge dela é a média simples da
  disponibilidade dos serviços com amostras conclusivas, com 99%
  apenas como alvo de referência; não é um SLO global nem uma janela
  mensal ponderada pelo tempo. O heatmap agrupa por `coleta_id`
  (janela curta de 60 segundos no histórico legado), e a latência
  histórica exclui bloqueado/desconhecido/fora do ar.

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
- Cron de 30 min não é tempo real absoluto e pode atrasar.
- Não é alerta oficial de nenhum serviço monitorado.
