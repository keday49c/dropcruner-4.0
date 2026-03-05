"""
DropCruner 4.0 - Testes de Conexão
Verifica conectividade com todas as APIs externas.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import settings


def test_stripe_connection():
    """Testa conexão com Stripe."""
    print("Testando Stripe...")
    try:
        from infrastructure.stripe_api import StripeClient
        client = StripeClient()
        result = client.test_connection()
        print(f"  Stripe: {'OK' if result else 'FALHA'}")
        if result:
            balance = client.get_balance()
            total = sum(b["amount"] / 100 for b in balance.get("available", []))
            print(f"  Saldo disponível: ${total:.2f}")
        return result
    except Exception as e:
        print(f"  Stripe: ERRO - {e}")
        return False


def test_shopify_connection():
    """Testa conexão com Shopify."""
    print("Testando Shopify...")
    try:
        from infrastructure.shopify_api import ShopifyClient
        client = ShopifyClient()
        shop = client.get_shop_info()
        name = shop.get("name", "")
        print(f"  Shopify: {'OK' if name else 'FALHA'}")
        if name:
            print(f"  Loja: {name}")
            print(f"  Domínio: {shop.get('domain', 'N/A')}")
        return bool(name)
    except Exception as e:
        print(f"  Shopify: ERRO - {e}")
        return False


def test_serpapi_connection():
    """Testa conexão com SERPAPI."""
    print("Testando SERPAPI...")
    try:
        from infrastructure.serpapi_client import SerpAPIClient
        client = SerpAPIClient()
        result = client.test_connection()
        print(f"  SERPAPI: {'OK' if result else 'FALHA'}")
        return result
    except Exception as e:
        print(f"  SERPAPI: ERRO - {e}")
        return False


def main():
    """Executa todos os testes de conexão."""
    print("=" * 50)
    print("DropCruner 4.0 - Testes de Conexão")
    print("=" * 50)

    results = {
        "stripe": test_stripe_connection(),
        "shopify": test_shopify_connection(),
        "serpapi": test_serpapi_connection(),
    }

    print("\n" + "=" * 50)
    print("RESUMO:")
    for service, ok in results.items():
        status = "✓ OK" if ok else "✗ FALHA"
        print(f"  {service}: {status}")

    all_ok = all(results.values())
    print(f"\nStatus geral: {'TODOS OK' if all_ok else 'PROBLEMAS DETECTADOS'}")
    return all_ok


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
