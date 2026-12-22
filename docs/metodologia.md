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
  baixado.
- Mede: tempo de DNS, validade do certificado TLS (quando legível),
  status HTTP e latência total até a resposta.
- Sem login, sem dado pessoal, sem contornar proteção anti-bot.

## Classificação de cada medição

| Status | Regra | Leitura |
| --- | --- | --- |
| operacional | HTTP 2xx/3xx em até 4 s | endpoint público respondeu |
| degradado | HTTP 2xx/3xx acima de 4 s, ou TLS expirado | respondeu, mas mal |
| fora_do_ar | HTTP 5xx, timeout ou conexão recusada | sinal forte de indisponibilidade do endpoint |
| bloqueado | HTTP 401/403/429 | o serviço recusou a sondagem; **não é queda confirmada** |
| desconhecido | falha de DNS a partir do coletor ou qualquer outro resultado | inconclusivo; DNS de um único coletor pode ser o problema, não o serviço; não vira verde nem vermelho |

## Degradação contra o próprio histórico

Além do limiar absoluto, a latência é comparada ao baseline do
próprio serviço: mediana + MAD (desvio absoluto mediano), z robusto
acima de 3,5 indica fora do padrão. Exige no mínimo 8 amostras;
sem histórico, não há veredito de anomalia.

## Incidentes

Um incidente abre após 2 medições consecutivas `fora_do_ar` do mesmo
serviço (uma falha isolada pode ser ruído da própria coleta) e fecha
na primeira medição `operacional`/`degradado`. `bloqueado` e
`desconhecido` não abrem nem fecham incidente.

## Disponibilidade, SLO e ranking

- Disponibilidade = medições no ar (operacional + degradado) /
  medições conclusivas. Bloqueado/desconhecido sai do denominador e
  é reportado como inconclusiva.
- SLO alvo de 99%; error budget restante mostra quanto do orçamento
  de erro ainda não foi consumido.
- Ranking ordena por disponibilidade e, em empate, latência mediana.

## Correlação

Degradações simultâneas (3+ serviços na mesma coleta) são exibidas
como **hipótese** de causa comum por categoria. Provedor de
nuvem/CDN não é afirmado sem evidência verificável.

## Limites que fazem parte do método

- Homepage responder **não** prova que app, Pix, login ou transação
  funciona. É um sinal do endpoint público, não teste ponta a ponta.
- A coleta roda em nuvem fora do Brasil (GitHub Actions); latência
  absoluta não representa a experiência de um usuário brasileiro —
  por isso a degradação é relativa ao histórico do próprio serviço.
- Cron de 30 min não é tempo real absoluto e pode atrasar.
- Não é alerta oficial de nenhum serviço monitorado.
