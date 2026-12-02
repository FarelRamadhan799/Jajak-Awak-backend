import requests
import logging
from django.core.cache import cache

logger = logging.getLogger(__name__)

def search_openfoodfacts(query, retries=2):
    cache_key = f"off_search:{query.lower().strip()}"
    cached = cache.get(cache_key)
    if cached is not None :
        return cached
    
    url = "https://world.openfoodfacts.org/cgi/search.pl"
    params = {
        "search_terms": query,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 50,
    }

    headers = {
        "User-Agent": "MyFitnessTrackerApp/1.0"
    }

    for attempt in range(retries + 1):
        try :
            print(f"--- MENCARI: {query} (percobaan ke-{attempt + 1}) ---")
            response = requests.get(url, params=params, headers=headers, timeout=5)
            print(f"STATUS API: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                products = data.get('products', [])
                print(f"DITEMUKAN: {len(products)} produk")

                results = []

                for product in products[:50]:
                    nutriments = product.get('nutriments', {})

                    results.append({
                        "name": product.get('product_name', 'Unknown'),
                        "external_id": product.get('code'),
                        "calories": nutriments.get('energy-kcal_100g', 0),
                        "protein": nutriments.get('proteins_100g', 0),
                        "carbs": nutriments.get('carbohydrates_100g', 0),
                        "fat": nutriments.get('fat_100g', 0),
                        "serving_size_grams": 100,
                    })

                cache.set(cache_key, results, timeout=60 * 60)
                return results

            if attempt == retries:
                return []
        
        except Exception as e:
            print(f"ERROR: {e}")
            if attempt == retries:
                return []
            
    return []
