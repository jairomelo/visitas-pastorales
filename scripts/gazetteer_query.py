# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "python-dotenv>=1.0.1",
#     "requests>=2.32.3",
# ]
# ///

import argparse
import json
import os
from pprint import pprint
from dotenv import load_dotenv
import requests

load_dotenv()

BASE_URL = "https://whgazetteer.org/"


def post_query(query, dataset, properties):
    reconcile = f"{BASE_URL}reconcile"
    payload = json.dumps({
        "queries": {
            "q1": {
                "query": query,
                "dataset": dataset,
                "properties": properties,
            }
        }
    })

    session = requests.Session()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "visitas-project (+https://jairomelo.com/visitas-pastorales; jmeloflorez@ucsb.edu)",
    }
    api_key = (os.getenv("WHG_API_KEY") or "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    session.headers.update(headers)

    response = session.post(reconcile, data=payload, timeout=20)
    return response


def format_properties(country, start_year, end_year):
    return [
        {"pid": "country", "v": country},
        {"pid": "start_year", "v": start_year},
        {"pid": "end_year", "v": end_year},
    ]


def get_high_score_result(results):
    if not results:
        return None
    sorted_results = sorted(results, key=lambda x: x.get("score", 0), reverse=True)
    return sorted_results[0]


def parse_data(response):
    if not response.ok:
        return {
            "id": None,
            "name": None,
            "alternative_names": [],
            "coordinates": None,
            "error": f"HTTP {response.status_code}: {response.text[:200]}",
        }
    try:
        data = response.json()
    except ValueError as exc:
        return {
            "id": None,
            "name": None,
            "alternative_names": [],
            "coordinates": None,
            "error": f"Invalid JSON response: {exc}",
        }

    results = (data.get("q1") or {}).get("result") or []
    high_score = get_high_score_result(results)
    return {
        "id": high_score.get("id") if high_score else None,
        "name": high_score.get("name") if high_score else None,
        "alternative_names": (high_score.get("alt_names") or []) if high_score else [],
        "coordinates": high_score.get("repr_point") if high_score else None,
    }


def query_gazetteer(query, dataset=14, country="MX", start_year=1700, end_year=1850):
    properties = format_properties(country, start_year, end_year)
    response = post_query(query, dataset, properties)
    return parse_data(response)


def main():
    parser = argparse.ArgumentParser(description="Query the World Historical Gazetteer API.")
    parser.add_argument("query", type=str, help="The place name to query.")
    parser.add_argument("--dataset", type=int, default=14, help="The dataset ID to query (default: 14).")
    parser.add_argument("--country", type=str, default="MX", help="The country code to filter results (default: MX).")
    parser.add_argument("--start_year", type=int, default=1700, help="The start year to filter results (default: 1700).")
    parser.add_argument("--end_year", type=int, default=1850, help="The end year to filter results (default: 1850).")
    args = parser.parse_args()

    parsed_data = query_gazetteer(
        args.query,
        args.dataset,
        args.country,
        args.start_year,
        args.end_year,
    )
    pprint(parsed_data, sort_dicts=False)


if __name__ == "__main__":
    main()
