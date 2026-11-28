# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "python-dotenv>=1.2.4",
#     "requests>=2.34.2",
# ]
# ///

import requests
import json
import os
from pprint import pprint
from dotenv import load_dotenv
import argparse

load_dotenv()

BASE_URL = "https://whgazetteer.org/"

def post_query(query, dataset, properties):
    reconcile = f"{BASE_URL}reconcile"
    payload = json.dumps({
        "queries": {
            "q1": {
                "query": query,
                "dataset": dataset,
                "properties": properties
            }
        }
    })

    session = requests.Session()
    session.headers.update({
        'Content-Type': 'application/json',
        'Authorization': f"Bearer {os.getenv('WHG_API_KEY')}",
        'User-Agent': 'visitas-project (+https://jairomelo.com/visitas-pastorales; jmeloflorez@ucsb.edu)'
    })

    response = session.post(reconcile, data=payload)

    return response

def format_properties(country, start_year, end_year):
    properties = [
        {
            "pid": "country",
            "v": country
        },
        {
            "pid": "start_year",
            "v": start_year
        },
        {
            "pid": "end_year",
            "v": end_year
        }
    ]
    return properties

def get_high_score_result(results):
    if not results:
        return None

    # Sort results by score in descending order
    sorted_results = sorted(results, key=lambda x: x.get("score", 0), reverse=True)
    
    # Return the result with the highest score
    return sorted_results[0]

def parse_data(response):
    results = response.json().get("q1", {}).get("result", [])
    high_score = get_high_score_result(results)
    return {
        "id": high_score.get("id") if high_score else None,
        "name": high_score.get("name") if high_score else None,
        "alternative_names": high_score.get("alt_names") if high_score else [],
        "coordinates": high_score.get("repr_point") if high_score else None
    }

def query_gazetteer(query, dataset, country, start_year, end_year):
    properties = format_properties(country, start_year, end_year)
    response = post_query(query, dataset, properties)
    parsed_data = parse_data(response)
    return parsed_data

def main():
    parser = argparse.ArgumentParser(description="Query the World Historical Gazetteer API.")
    parser.add_argument("query", type=str, help="The place name to query.")
    parser.add_argument("--dataset", type=int, default=14, help="The dataset ID to query (default: 14).")
    parser.add_argument("--country", type=str, default="MX", help="The country code to filter results (default: MX).")
    parser.add_argument("--start_year", type=int, default=1700, help="The start year to filter results (default: 1700).")
    parser.add_argument("--end_year", type=int, default=1850, help="The end year to filter results (default: 1850).")
    args = parser.parse_args()
    query = args.query
    dataset = args.dataset
    country = args.country
    start_year = args.start_year
    end_year = args.end_year

    parsed_data = query_gazetteer(query, dataset, country, start_year, end_year)
    pprint(parsed_data, sort_dicts=False)

if __name__ == "__main__":
    main()
