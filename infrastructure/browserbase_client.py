"""
DropCruner 4.0 - Browserbase Client
Cliente para automação de navegação e scraping estruturado.

Utilizado para coletar dados de fornecedores, preços e informações
de produtos que não estão disponíveis via APIs tradicionais.
"""

import requests
from typing import Optional
from config.logging_config import get_agent_logger

logger = get_agent_logger("browserbase_client")


class BrowserbaseClient:
    """
    Cliente para automação de navegação web.

    Implementa scraping estruturado para coleta de dados de
    fornecedores, preços de concorrentes e informações de produtos.
    """

    def __init__(self, api_key: str = ""):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        })

    def scrape_product_page(self, url: str) -> dict:
        """
        Faz scraping de uma página de produto para extrair informações.
        Retorna título, preço, descrição, imagens e avaliações.
        """
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, "html.parser")

            # Extrai dados genéricos (adaptável por site)
            title = soup.find("title")
            title_text = title.get_text(strip=True) if title else ""

            # Busca preço em meta tags ou elementos comuns
            price = ""
            price_meta = soup.find("meta", {"property": "product:price:amount"})
            if price_meta:
                price = price_meta.get("content", "")

            # Busca imagens do produto
            images = []
            for img in soup.find_all("img"):
                src = img.get("src", "")
                if src and any(kw in src.lower() for kw in ["product", "item", "goods"]):
                    images.append(src)

            # Busca descrição
            description = ""
            desc_meta = soup.find("meta", {"name": "description"})
            if desc_meta:
                description = desc_meta.get("content", "")

            return {
                "url": url,
                "title": title_text,
                "price": price,
                "description": description,
                "images": images[:10],
                "success": True,
            }

        except Exception as e:
            logger.error(f"Erro no scraping de {url}: {e}")
            return {"url": url, "success": False, "error": str(e)}

    def scrape_supplier_prices(self, product_name: str, supplier_urls: list) -> list:
        """
        Coleta preços de múltiplos fornecedores para um produto.
        """
        results = []
        for url in supplier_urls:
            try:
                data = self.scrape_product_page(url)
                if data.get("success"):
                    results.append({
                        "supplier_url": url,
                        "price": data.get("price", "N/A"),
                        "title": data.get("title", ""),
                        "available": True,
                    })
                else:
                    results.append({
                        "supplier_url": url,
                        "available": False,
                        "error": data.get("error", "Unknown"),
                    })
            except Exception as e:
                results.append({
                    "supplier_url": url,
                    "available": False,
                    "error": str(e),
                })

        return results

    def check_url_status(self, url: str) -> dict:
        """Verifica o status de uma URL (ativa, bloqueada, etc.)."""
        try:
            response = self.session.head(url, timeout=10, allow_redirects=True)
            return {
                "url": url,
                "status_code": response.status_code,
                "is_active": response.status_code == 200,
                "final_url": response.url,
                "redirected": response.url != url,
            }
        except Exception as e:
            return {
                "url": url,
                "status_code": 0,
                "is_active": False,
                "error": str(e),
            }
