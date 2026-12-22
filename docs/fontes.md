# Fontes e endpoints

Todos os endpoints são páginas públicas HTTPS, sem login. A lista
viva está em `src/caiu_ai/catalogo.py` (fonte única da verdade) e é
exibida na página "Metodologia e fontes" do dashboard.

## Critérios de inclusão

1. Serviço essencial ou de uso massivo no Brasil (governo, bancos,
   operadoras, streaming, e-commerce, comunicação).
2. Endpoint público estável, sondável com 1 requisição leve.
3. Nenhum dado pessoal, nenhuma credencial, nenhum contorno de
   proteção anti-bot: quem responde 403/429 aparece como
   "bloqueado", e isso é informação honesta, não defeito escondido.

## Categorias (30 serviços)

- **Governo:** gov.br, Meu INSS, Receita Federal, Banco Central.
- **Bancos e Pix:** página oficial do Pix no BCB (não testa
  transação), Caixa, Banco do Brasil, Itaú, Bradesco, Santander,
  Nubank, Inter.
- **Operadoras:** Vivo, Claro, TIM, Oi.
- **Streaming:** Netflix, Globoplay, YouTube, Spotify, Twitch,
  Prime Video.
- **E-commerce:** Mercado Livre, Amazon Brasil, Shopee, Magazine Luiza.
- **Comunicação:** WhatsApp, Instagram, X, Telegram (páginas
  públicas; não testa envio de mensagens).

## Primeira coleta real (evidência)

Em 22/12/2026, às 19:59 (America/Sao_Paulo), a primeira coleta real
sondou os 30 serviços: **23 operacionais, 6 bloqueados com HTTP 403**
(Caixa, Banco do Brasil, Itaú, Santander, Vivo e Magazine Luiza —
proteção anti-bot recusando a sondagem identificada) e **1 falha de
DNS** (Globoplay, a partir do ambiente de coleta usado naquele
momento — monitores externos mostravam o serviço no ar, então a
falha era do DNS do coletor). Por isso falha de DNS de um único
coletor é classificada como `desconhecido`, nunca como queda, e
nenhum bloqueio foi tratado como queda. As medições estão
em `data/tratado/medicoes.jsonl` com manifesto e hash.

## Remoção de serviço

Se algum serviço pedir para não ser sondado, ele sai do catálogo.
Monitoramento público responsável também é saber parar.
