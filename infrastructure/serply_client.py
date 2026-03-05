"""
DropCruner 4.0 - Serply API Client
Cliente para interação com a Serply API (substituto da SERPAPI).

Fornece dados de tendência, volume de busca, competição e shopping
usando os endpoints da Serply API (https://api.serply.io/v1).
"""

import requests
from urllib.parse import quote
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import settings
from config.constants import (
    SERPLY_DEFAULT_COUNTRY,
    SERPLY_DEFAULT_LANGUAGE,
    SERPLY_MAX_RESULTS,
)
from config.logging_config import get_agent_logger

logger = get_agent_logger("serply_client")

SERPLY_BASE_URL = "https://api.serply.io/v1"


class SerplyClient:
    """
    Cliente para a Serply API.

    Fornece acesso a dados de busca do Google, Google Shopping
    e Google News para alimentar o Alpha Engine.
    Substitui o antigo SerpAPIClient mantendo a mesma interface.
    """

    def __init__(self):
        self.api_key = settings.serply.api_key
        if not self.api_key:
            logger.warning("Serply API key não configurada")
        self.headers = {
            "X-Api-Key": self.api_key,
            "Content-Type": "application/json",
            "X-User-Agent": "desktop",
            "X-Proxy-Location": SERPLY_DEFAULT_COUNTRY.upper(),
        }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=15),
    )
    def _request(self, endpoint: str, params: dict = None) -> dict:
        """Executa uma requisição à Serply API."""
        url = f"{SERPLY_BASE_URL}{endpoint}"

        try:
            response = requests.get(
                url,
                headers=self.headers,
                params=params or {},
                timeout=30,
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Erro na requisição Serply: {e}")
            raise

    def search_trends(self, query: str, category: str = "general") -> dict:
        """
        Busca tendências de produtos usando Google Search via Serply.
        Retorna dados orgânicos e métricas de interesse.
        """
        search_query = f"{query} trending products {category}"
        encoded_query = quote(search_query)

        try:
            result = self._request(f"/search/{encoded_query}", {
                "num": 20,
                "gl": SERPLY_DEFAULT_COUNTRY,
                "hl": SERPLY_DEFAULT_LANGUAGE,
            })

            trends = []
            for item in result.get("results", []):
                trends.append({
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("description", ""),
                    "position": item.get("position", 0),
                })

            # Extrai dados de knowledge graph se disponível
            knowledge = result.get("knowledge_graph", {})

            return {
                "query": query,
                "category": category,
                "total_results": result.get("search_information", {}).get("total_results", 0),
                "trends": trends,
                "knowledge_graph": {
                    "title": knowledge.get("title", ""),
                    "description": knowledge.get("description", ""),
                } if knowledge else None,
                "related_searches": [
                    rs.get("query", "") for rs in result.get("related_searches", [])
                ],
            }

        except Exception as e:
            logger.error(f"Erro na busca de tendências: {e}")
            return {"error": str(e), "trends": []}

    def search_shopping(self, query: str, min_price: float = None, max_price: float = None) -> dict:
        """
        Busca produtos no Google Shopping via Serply.
        Retorna preços, vendedores e métricas de competição.
        """
        encoded_query = quote(query)

        try:
            params = {
                "gl": SERPLY_DEFAULT_COUNTRY,
                "hl": SERPLY_DEFAULT_LANGUAGE,
            }

            result = self._request(f"/product/search/{encoded_query}", params)

            shopping_results = []
            for item in result.get("results", []):
                price_str = item.get("price", "0")
                try:
                    extracted_price = float(
                        price_str.replace("R$", "").replace("$", "")
                        .replace(",", ".").replace(" ", "").strip()
                    )
                except (ValueError, AttributeError):
                    extracted_price = 0

                shopping_results.append({
                    "title": item.get("title", ""),
                    "price": price_str,
                    "extracted_price": extracted_price,
                    "source": item.get("source", ""),
                    "link": item.get("link", ""),
                    "rating": item.get("rating", 0),
                    "reviews": item.get("reviews", 0),
                    "thumbnail": item.get("thumbnail", ""),
                })

            # Filtra por preço se especificado
            if min_price:
                shopping_results = [r for r in shopping_results if r["extracted_price"] >= min_price]
            if max_price:
                shopping_results = [r for r in shopping_results if r["extracted_price"] <= max_price]

            # Calcula métricas de competição
            prices = [r["extracted_price"] for r in shopping_results if r["extracted_price"] > 0]
            avg_price = sum(prices) / len(prices) if prices else 0
            price_range = max(prices) - min(prices) if len(prices) > 1 else 0

            return {
                "query": query,
                "total_results": len(shopping_results),
                "shopping_results": shopping_results,
                "price_analysis": {
                    "avg_price": round(avg_price, 2),
                    "min_price": min(prices) if prices else 0,
                    "max_price": max(prices) if prices else 0,
                    "price_range": round(price_range, 2),
                    "competitor_count": len(shopping_results),
                },
            }

        except Exception as e:
            logger.error(f"Erro na busca de shopping: {e}")
            return {"error": str(e), "shopping_results": []}

    def get_search_volumes(self, keywords: list) -> dict:
        """
        Estima volume de busca para uma lista de keywords.
        Usa Google News como proxy para interesse relativo
        (Serply não tem endpoint de Trends direto).
        """
        results = {}

        for keyword in keywords:
            try:
                encoded_keyword = quote(keyword)
                result = self._request(f"/news/{encoded_keyword}", {
                    "gl": SERPLY_DEFAULT_COUNTRY,
                    "hl": SERPLY_DEFAULT_LANGUAGE,
                    "num": 20,
                })

                news_results = result.get("results", [])
                news_count = len(news_results)

                # Usa contagem de notícias como proxy de interesse
                # Mais notícias = mais interesse/tendência
                current_interest = min(news_count * 5, 100)
                avg_interest = 50  # baseline
                trend_velocity = ((current_interest - avg_interest) / avg_interest * 100) if avg_interest > 0 else 0

                results[keyword] = {
                    "current_interest": current_interest,
                    "avg_interest": avg_interest,
                    "trend_velocity": round(trend_velocity, 2),
                    "data_points": news_count,
                    "is_trending": trend_velocity > 10,
                    "news_count": news_count,
                }

            except Exception as e:
                logger.error(f"Erro ao obter volume para '{keyword}': {e}")
                results[keyword] = {"error": str(e)}

        return results

    def search_news(self, query: str, num: int = 10) -> dict:
        """
        Busca notícias relacionadas a um termo via Serply News API.
        """
        encoded_query = quote(query)

        try:
            result = self._request(f"/news/{encoded_query}", {
                "gl": SERPLY_DEFAULT_COUNTRY,
                "hl": SERPLY_DEFAULT_LANGUAGE,
                "num": num,
            })

            news = []
            for item in result.get("results", []):
                news.append({
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("description", ""),
                    "source": item.get("source", ""),
                    "date": item.get("date", ""),
                })

            return {
                "query": query,
                "total_results": len(news),
                "news": news,
            }

        except Exception as e:
            logger.error(f"Erro na busca de notícias: {e}")
            return {"error": str(e), "news": []}

    def analyze_competition(self, keyword: str) -> dict:
        """
        Analisa a competição para um keyword específico.
        Retorna métricas de saturação e densidade de anúncios.
        """
        encoded_keyword = quote(keyword)

        try:
            result = self._request(f"/search/{encoded_keyword}", {
                "num": 50,
                "gl": SERPLY_DEFAULT_COUNTRY,
                "hl": SERPLY_DEFAULT_LANGUAGE,
            })

            organic_count = len(result.get("results", []))
            ads_count = len(result.get("ads", []))
            shopping_count = len(result.get("shopping_results", []))
            total_results = result.get("search_information", {}).get("total_results", 0)

            # Calcula índice de saturação (0-1)
            saturation_index = min(
                (organic_count / 50 * 0.3) +
                (ads_count / 10 * 0.4) +
                (shopping_count / 20 * 0.3),
                1.0,
            )

            return {
                "keyword": keyword,
                "total_results": total_results,
                "organic_results": organic_count,
                "ads_count": ads_count,
                "shopping_results": shopping_count,
                "saturation_index": round(saturation_index, 3),
                "ad_density": ads_count,
                "competition_level": "high" if saturation_index > 0.7 else
                                    "medium" if saturation_index > 0.4 else "low",
            }

        except Exception as e:
            logger.error(f"Erro na análise de competição: {e}")
            return {"error": str(e)}

    def test_connection(self) -> bool:
        """Testa a conexão com a Serply API."""
        if not self.api_key:
            logger.error("Serply: Chave não configurada")
            return False

        try:
            encoded_query = quote("test")
            self._request(f"/search/{encoded_query}", {"num": 1})
            logger.info("Conexão Serply: OK")
            return True
        except Exception as e:
            logger.error(f"Conexão Serply: FALHA - {e}")
            return False


# Alias para compatibilidade com código antigo
SerpAPIClient = SerplyClient
