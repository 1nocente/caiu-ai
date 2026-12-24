![Caiu Aí? — O NOC público da internet brasileira](docs/assets/banner.svg)

### O Pix caiu ou é a sua internet?

Observatório público que sonda, a cada 30 minutos, os serviços
essenciais do Brasil — governo, bancos, operadoras, streaming,
e-commerce e comunicação — e mostra o que a **medição técnica** diz:
status, latência, disponibilidade, incidentes e ranking de
confiabilidade. Com a disciplina de um centro de operações: cada
número tem endpoint, data, método e motivo.

![Testes](https://github.com/1nocente/caiu-ai/actions/workflows/testes.yml/badge.svg)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Infraestrutura R$ 0/mês](https://img.shields.io/badge/infraestrutura-R%24%200%2Fm%C3%AAs-3ddc97)
![Licença MIT](https://img.shields.io/badge/c%C3%B3digo-MIT-blue)

**[Abrir o dashboard ao vivo](https://caiu-ai.streamlit.app/)** ·
[Metodologia](docs/metodologia.md) · [Fontes e endpoints](docs/fontes.md) ·
[Operação](docs/operacao.md) · [Decisões](docs/decisoes.md)

> **Projeto experimental de portfólio. Não é alerta oficial** de
> nenhum serviço monitorado. Homepage responder não prova que app,
> Pix, login ou transação funciona.

## A pergunta

> Quando o banco não abre, o gov.br trava ou o streaming fica
> carregando, o problema é seu, da operadora ou do serviço?

Hoje a resposta costuma vir de contagem de reclamações. O Caiu Aí?
responde sondando o endpoint público de cada serviço — DNS, TLS,
status HTTP e latência — e tratando o resultado com regras de NOC:
bloqueio anti-bot não é queda, uma falha isolada não é incidente e
degradação é desvio do próprio histórico do serviço.

## O que dá para ver no dashboard

| Página | O que mostra |
| --- | --- |
| **Visão geral (wallboard)** | Busca rápida por serviço, verificação ao vivo compartilhada, semáforo dos 30 serviços por categoria, latência e motivo de cada leitura, degradações simultâneas no histórico |
| **Serviços** | Faixa visual das últimas medições, série de latência em horário de Brasília, disponibilidade, SLO de 99%, error budget e avaliação contra o baseline do serviço |
| **Incidentes** | Linha do tempo de quedas confirmadas (2+ falhas seguidas), abertas e resolvidas |
| **Ranking de confiabilidade** | Quem ficou mais tempo no ar, com latência mediana e medições inconclusivas à mostra |
| **Visualização premium** | Leitura visual do histórico registrado: KPIs da última coleta, disponibilidade média por amostras conclusivas, latência histórica, heatmap por lote, ranking, serviços e incidentes — sem sondagem ao vivo |
| **Metodologia e fontes** | Como cada número é calculado e qual endpoint é sondado |

## Destaques técnicos

- **Bloqueado ≠ fora do ar:** HTTP 401/403/429 ou desafio anti-bot
  servido com HTTP 200 é proteção recusando a sondagem identificada.
  Vira status próprio, sai do denominador da disponibilidade e nunca
  é contornado. Erro ambíguo de DNS, TLS, proxy ou conexão
  interrompida a partir do coletor vira `desconhecido`, não falso
  vermelho. Na primeira coleta real (22/12/2026, 19:59 BRT), 6 dos 30
  serviços bloquearam — e o painel mostra isso em vez de maquiar.
- **Degradação contra o próprio histórico:** diagnóstico por mediana
  + MAD (z robusto > 3,5, com pisos de variação), porque a coleta roda
  em nuvem fora do Brasil. O status gravado usa limiar absoluto de
  4 s ou TLS expirado; o baseline não reclassifica sozinho a medição.
- **Incidente sem ruído:** só abre após 2 medições conclusivas fora
  do ar sem resposta válida entre elas e fecha na primeira resposta
  válida. Bloqueado/desconhecido não abre, não fecha e não reseta a
  sequência.
- **SLO e error budget:** alvo de 99% sobre amostras conclusivas,
  com o orçamento de erro restante por serviço. Ainda não é uma
  janela mensal ponderada pelo tempo nem desconta intervalos sem
  coleta.
- **Correlação rotulada como hipótese:** degradações simultâneas são
  exibidas por categoria, sem afirmar provedor de nuvem/CDN sem
  evidência.
- **Dado auditável:** medições em JSONL versionado com retenção de
  90 dias, teto de linhas e manifesto com SHA-256. Exemplo sintético
  fica em pasta separada, rotulado, e nunca se mistura ao dado real.

## Stack

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.x-150458?logo=pandas&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-gr%C3%A1ficos-3F4F75?logo=plotly&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-coleta%20%2B%20testes-2088FF?logo=githubactions&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-testes-0A9EDC?logo=pytest&logoColor=white)

| Camada | Tecnologias | Papel no sistema |
| --- | --- | --- |
| **Sondagem** | Python, Requests, socket/ssl | DNS, TLS, HTTP e latência de 30 endpoints públicos, com User-Agent identificável |
| **Análise** | Python (biblioteca padrão) | Baseline mediana/MAD, incidentes, disponibilidade, SLO, ranking e correlação |
| **Dados** | JSONL versionado + manifesto SHA-256 | Histórico auditável no Git, com retenção de 90 dias |
| **Visualização** | Streamlit, Plotly, pandas | Wallboard público em pt-BR, tema escuro de NOC |
| **Automação** | GitHub Actions | Coleta a cada 30 min e testes em push/PR para `main` |
| **Qualidade** | pytest | Classificação, baseline, incidentes, SLO, retenção, catálogo e carga do dashboard |
| **Publicação** | Streamlit Community Cloud | Dashboard público sem custo de infraestrutura |

## Arquitetura

```mermaid
flowchart LR
    A[30 endpoints públicos<br/>governo · bancos · operadoras<br/>streaming · e-commerce · comunicação]
    --> B[GitHub Actions<br/>coleta a cada 30 min]
    B --> C[Sondagem leve<br/>DNS · TLS · HTTP · latência]
    C --> D[Classificação explicável<br/>operacional · degradado · fora<br/>bloqueado · desconhecido]
    D --> E[JSONL versionado<br/>retenção 90 dias + manifesto]
    E --> F[Análise NOC<br/>baseline · incidentes · SLO<br/>ranking · correlação]
    F --> G[Dashboard Streamlit<br/>wallboard público em pt-BR]
```

Tudo roda em nuvem gratuita: GitHub Actions coleta e testa, o
repositório guarda as medições e o Streamlit Community Cloud publica
o dashboard. Sem cartão e sem chave de API. Os limites dos planos
gratuitos podem mudar; o desenho não promete gratuidade perpétua,
tempo real absoluto nem disponibilidade 24/7.

## Serviços monitorados

30 serviços em 6 categorias — governo (gov.br, Meu INSS, Receita
Federal, Banco Central), bancos e Pix (página oficial do Pix no BCB,
Caixa, BB, Itaú, Bradesco, Santander, Nubank, Inter), operadoras
(Vivo, Claro, TIM, Oi), streaming (Netflix, Globoplay, YouTube,
Spotify, Twitch, Prime Video), e-commerce (Mercado Livre, Amazon
Brasil, Shopee, Magalu) e comunicação (WhatsApp, Instagram, X,
Telegram). Critérios e endpoints: [docs/fontes.md](docs/fontes.md).

## Como rodar localmente

Requer Python 3.12.

```bash
git clone https://github.com/1nocente/caiu-ai.git
cd caiu-ai
pip install -r requirements.txt -r requirements-coleta.txt -r requirements-dev.txt
python scripts/coletar.py     # coleta real dos 30 serviços
python -m pytest -q           # suíte de testes
streamlit run app.py          # dashboard local
```

Os requirements são separados por uso: `requirements.txt` para o
app, `requirements-coleta.txt` para a sondagem e
`requirements-dev.txt` para desenvolvimento e testes.

## Estrutura do repositório

```text
caiu-ai/
├── app.py                      # dashboard Streamlit, 6 páginas
├── src/caiu_ai/
│   ├── catalogo.py             # 30 serviços e endpoints (fonte única)
│   ├── probe.py                # sondagem DNS/TLS/HTTP e classificação
│   ├── analise.py              # baseline, SLO, ranking, correlação
│   ├── incidentes.py           # abertura/fechamento de incidentes
│   ├── premium.py              # visualização premium do histórico
│   ├── armazenamento.py        # JSONL, retenção e manifesto
│   └── dados.py                # carga real vs. exemplo rotulado
├── scripts/
│   ├── coletar.py              # CLI de coleta real
│   └── gerar_exemplo.py        # exemplo sintético determinístico
├── data/
│   ├── tratado/                # medições reais + manifesto
│   └── exemplo/                # sintético rotulado, nunca misturado
├── docs/                       # metodologia, fontes, operação, decisões
└── tests/                      # pytest
```

## Limitações, sem maquiagem

- **Não é alerta oficial** e não substitui os canais dos serviços.
- **Homepage no ar ≠ serviço funcionando.** Não testa app, login,
  Pix, mensagem nem transação; é um sinal do endpoint público.
- **Coleta fora do Brasil.** Latência absoluta não é a experiência
  do usuário brasileiro; por isso a degradação é relativa.
- **Quem bloqueia aparece como bloqueado.** Bancos e operadoras com
  proteção anti-bot podem ficar inconclusivos por longos períodos —
  isso é mostrado, não escondido, e nunca contornado.
- **Cron de 30 min pode atrasar** e o dashboard gratuito pode
  hibernar. Não é tempo real absoluto nem SLA.
- **Correlação é hipótese.** Simultaneidade não prova causa comum.

## Roadmap

- Acumular histórico real e publicar o primeiro ranking mensal de
  confiabilidade com dados próprios
- Canal público de alertas de incidente confirmado (só após provar
  a confiabilidade do sinal)
- Prints reais do wallboard neste README
- Avaliar novos serviços essenciais somente com endpoint público
  defensável e sondagem respeitosa

## Autor

Feito por **Pedro Inocente**, analista de monitoramento NOC e
estudante de Ciência de Dados na FIAP.

- GitHub: [@1nocente](https://github.com/1nocente)
- LinkedIn: [Pedro Inocente](https://www.linkedin.com/in/pedroinocente/)

## Licença

Código próprio sob licença MIT. Os serviços monitorados pertencem
aos seus respectivos donos; este projeto apenas sonda endpoints
públicos de forma leve e identificada.
