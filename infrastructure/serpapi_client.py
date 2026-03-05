"""
DropCruner 4.0 - SERPAPI Client
Cliente para interação com a SERPAPI (Google Search Results API).

Fornece dados de tendência, volume de busca, competição e shopping.
"""

import requests
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import settings
from config.constants import (
    SERPAPI_ENGINE_GOOGLE,
    SERPAPI_ENGINE_GOOGLE_TRENDS,
    SERPAPI_ENGINE_GOOGLE_SHOPPING,
    SERPAPI_DEFAULT_COUNTRY,
    SERPAPI_DEFAULT_LANGUAGE,
    SERPAPI_MAX_RESULTS,
)
from config.logging_config import get_agent_logger

logger = get_agent_logger("serpapi_client")

SERPAPI_BASE_URL = "https://serpapi.com/search"


class SerpAPIClient:
    """
    Cliente para a SERPAPI.

    Fornece acesso a dados de busca do Google, Google Trends
    e Google Shopping para alimentar o Alpha Engine.
    """

    def __init__(self):
        self.api_key = settings.serpapi.api_key
        if not self.api_key:
            logger.warning("SERPAPI API key não configurada")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=15),
    )
    def _request(self, params: dict) -> dict:
        """Executa uma requisição à SERPAPI."""
        params["api_key"] = self.api_key
        params["output"] = "json"

        try:
            response = requests.get(SERPAPI_BASE_URL, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Erro na requisição SERPAPI: {e}")
            raise

    def search_trends(self, query: str, category: str = "general") -> dict:
        """
        Busca tendências de produtos usando Google Search.
        Retorna dados orgânicos e métricas de interesse.
        """
        params = {
            "engine": SERPAPI_ENGINE_GOOGLE,
            "q": f"{query} trending products {category}",
            "gl": SERPAPI_DEFAULT_COUNTRY,
            "hl": SERPAPI_DEFAULT_LANGUAGE,
            "num": 20,
        }

        try:
            result = self._request(params)

            trends = []
            for item in result.get("organic_results", []):
                trends.append({
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("snippet", ""),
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
        Busca produtos no Google Shopping.
        Retorna preços, vendedores e métricas de competição.
        """
        params = {
            "engine": SERPAPI_ENGINE_GOOGLE_SHOPPING,
            "q": query,
            "gl": SERPAPI_DEFAULT_COUNTRY,
            "hl": SERPAPI_DEFAULT_LANGUAGE,
        }

        if min_price:
            params["tbs"] = f"mr:1,price:1,ppr_min:{min_price}"
        if max_price:
            params["tbs"] = f"mr:1,price:1,ppr_max:{max_price}"

        try:
            result = self._request(params)

            shopping_results = []
            for item in result.get("shopping_results", []):
                shopping_results.append({
                    "title": item.get("title", ""),
                    "price": item.get("price", ""),
                    "extracted_price": item.get("extracted_price", 0),
                    "source": item.get("source", ""),
                    "link": item.get("link", ""),
                    "rating": item.get("rating", 0),
                    "reviews": item.get("reviews", 0),
                    "thumbnail": item.get("thumbnail", ""),
                })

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
        Usa Google Trends como proxy para volume relativo.
        """
        results = {}

        for keyword in keywords:
            try:
                params = {
                    "engine": SERPAPI_ENGINE_GOOGLE_TRENDS,
                    "q": keyword,
                    "geo": SERPAPI_DEFAULT_COUNTRY.upper(),
                    "data_type": "TIMESERIES",
                }

                result = self._request(params)
                interest_over_time = result.get("interest_over_time", {})
                timeline = interest_over_time.get("timeline_data", [])

                if timeline:
                    values = []
                    for point in timeline:
                        for val in point.get("values", []):
                            extracted = val.get("extracted_value", 0)
                            if extracted:
                                values.append(extracted)

                    current = values[-1] if values else 0
                    avg = sum(values) / len(values) if values else 0
                    trend_velocity = ((current - avg) / avg * 100) if avg > 0 else 0

                    results[keyword] = {
                        "current_interest": current,
                        "avg_interest": round(avg, 2),
                        "trend_velocity": round(trend_velocity, 2),
                        "data_points": len(values),
                        "is_trending": trend_velocity > 10,
                    }
                else:
                    results[keyword] = {
                        "current_interest": 0,
                        "avg_interest": 0,
                        "trend_velocity": 0,
                        "data_points": 0,
                        "is_trending": False,
                    }

            except Exception as e:
                logger.error(f"Erro ao obter volume para '{keyword}': {e}")
                results[keyword] = {"error": str(e)}

        return results

    def analyze_competition(self, keyword: str) -> dict:
        """
        Analisa a competição para um keyword específico.
        Retorna métricas de saturação e densidade de anúncios.
        """
        params = {
            "engine": SERPAPI_ENGINE_GOOGLE,
            "q": keyword,
            "gl": SERPAPI_DEFAULT_COUNTRY,
            "hl": SERPAPI_DEFAULT_LANGUAGE,
            "num": 50,
        }

        try:
            result = self._request(params)

            organic_count = len(result.get("organic_results", []))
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
        """Testa a conexão com a SERPAPI."""
        if not self.api_key:
            logger.error("SERPAPI: Chave não configurada")
            return False

        try:
            params = {
                "engine": "google",
                "q": "test",
                "num": 1,
            }
            self._request(params)
            logger.info("Conexão SERPAPI: OK")
            return True
        except Exception as e:
            logger.error(f"Conexão SERPAPI: FALHA - {e}")
            return False
