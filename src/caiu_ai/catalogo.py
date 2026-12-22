"""Catálogo de serviços monitorados.

Critérios de inclusão (ver docs/fontes.md):
- endpoint público HTTPS, sem login e sem dado pessoal;
- serviço essencial ou de uso massivo no Brasil;
- sondagem leve (1 requisição por coleta) não interfere no serviço.
Homepage responder NÃO prova que app, Pix ou transação funciona.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Servico:
    id: str
    nome: str
    categoria: str
    url: str
    descricao: str
    # Tags para correlação. Só categoria/segmento verificável;
    # provedor de nuvem/CDN não é afirmado sem evidência.
    tags: tuple[str, ...] = ()


SERVICOS: tuple[Servico, ...] = (
    # Governo e serviços essenciais
    Servico("gov-br", "gov.br", "Governo", "https://www.gov.br/pt-br",
            "Portal de serviços do governo federal", ("governo", "essencial")),
    Servico("meu-inss", "Meu INSS", "Governo", "https://meu.inss.gov.br",
            "Serviços previdenciários do INSS", ("governo", "essencial")),
    Servico("receita-federal", "Receita Federal", "Governo",
            "https://www.gov.br/receitafederal/pt-br",
            "Portal da Receita Federal", ("governo", "essencial")),
    Servico("bcb", "Banco Central", "Governo", "https://www.bcb.gov.br",
            "Portal do Banco Central do Brasil", ("governo", "financeiro")),
    Servico("bcb-pix", "Pix (página do BCB)", "Bancos e Pix",
            "https://www.bcb.gov.br/estabilidadefinanceira/pix",
            "Página oficial do Pix no BCB — não testa transação Pix",
            ("financeiro", "pix")),
    # Bancos
    Servico("caixa", "Caixa Econômica Federal", "Bancos e Pix",
            "https://www.caixa.gov.br", "Portal público da Caixa", ("financeiro",)),
    Servico("banco-do-brasil", "Banco do Brasil", "Bancos e Pix",
            "https://www.bb.com.br", "Portal público do BB", ("financeiro",)),
    Servico("itau", "Itaú", "Bancos e Pix", "https://www.itau.com.br",
            "Portal público do Itaú", ("financeiro",)),
    Servico("bradesco", "Bradesco", "Bancos e Pix", "https://banco.bradesco",
            "Portal público do Bradesco", ("financeiro",)),
    Servico("santander", "Santander", "Bancos e Pix",
            "https://www.santander.com.br", "Portal público do Santander",
            ("financeiro",)),
    Servico("nubank", "Nubank", "Bancos e Pix", "https://nubank.com.br",
            "Portal público do Nubank", ("financeiro",)),
    Servico("inter", "Inter", "Bancos e Pix", "https://inter.co",
            "Portal público do Inter", ("financeiro",)),
    # Operadoras
    Servico("vivo", "Vivo", "Operadoras", "https://www.vivo.com.br",
            "Portal público da Vivo", ("telecom",)),
    Servico("claro", "Claro", "Operadoras", "https://www.claro.com.br",
            "Portal público da Claro", ("telecom",)),
    Servico("tim", "TIM", "Operadoras", "https://www.tim.com.br",
            "Portal público da TIM", ("telecom",)),
    Servico("oi", "Oi", "Operadoras", "https://www.oi.com.br",
            "Portal público da Oi", ("telecom",)),
    # Streaming
    Servico("netflix", "Netflix", "Streaming", "https://www.netflix.com/br/",
            "Página pública da Netflix Brasil", ("streaming",)),
    Servico("globoplay", "Globoplay", "Streaming", "https://globoplay.globo.com",
            "Página pública do Globoplay", ("streaming",)),
    Servico("youtube", "YouTube", "Streaming", "https://www.youtube.com",
            "Página pública do YouTube", ("streaming",)),
    Servico("spotify", "Spotify", "Streaming", "https://open.spotify.com",
            "Player web público do Spotify", ("streaming",)),
    Servico("twitch", "Twitch", "Streaming", "https://www.twitch.tv",
            "Página pública da Twitch", ("streaming",)),
    Servico("prime-video", "Prime Video", "Streaming",
            "https://www.primevideo.com", "Página pública do Prime Video",
            ("streaming",)),
    # E-commerce
    Servico("mercado-livre", "Mercado Livre", "E-commerce",
            "https://www.mercadolivre.com.br", "Portal público do Mercado Livre",
            ("ecommerce",)),
    Servico("amazon-br", "Amazon Brasil", "E-commerce",
            "https://www.amazon.com.br", "Portal público da Amazon Brasil",
            ("ecommerce",)),
    Servico("shopee", "Shopee", "E-commerce", "https://shopee.com.br",
            "Portal público da Shopee", ("ecommerce",)),
    Servico("magalu", "Magazine Luiza", "E-commerce",
            "https://www.magazineluiza.com.br", "Portal público do Magalu",
            ("ecommerce",)),
    # Comunicação
    Servico("whatsapp", "WhatsApp", "Comunicação", "https://www.whatsapp.com",
            "Página pública do WhatsApp — não testa mensagens", ("comunicacao",)),
    Servico("instagram", "Instagram", "Comunicação", "https://www.instagram.com",
            "Página pública do Instagram", ("comunicacao",)),
    Servico("x", "X", "Comunicação", "https://x.com",
            "Página pública do X", ("comunicacao",)),
    Servico("telegram", "Telegram", "Comunicação", "https://telegram.org",
            "Página pública do Telegram", ("comunicacao",)),
)

POR_ID: dict[str, Servico] = {s.id: s for s in SERVICOS}
CATEGORIAS: tuple[str, ...] = tuple(dict.fromkeys(s.categoria for s in SERVICOS))
