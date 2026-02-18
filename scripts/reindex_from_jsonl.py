import json
from elasticsearch import Elasticsearch, helpers
import os

ES_HOST = os.environ.get("ES_HOST", "http://elasticsearch:9200")
INDEX = "merits"
JSONL_FILE = "/app/merits.jsonl"

es = Elasticsearch(ES_HOST)

# Wait until ES is reachable
for _ in range(30):
    try:
        if es.ping():
            break
    except Exception:
        pass

# Create index only if it doesn't exist
if not es.indices.exists(index=INDEX):
    es.indices.create(index=INDEX)

actions = []
with open(JSONL_FILE, "r", encoding="utf-8") as f:
    for line in f:
        doc = json.loads(line)
        actions.append({
            "_op_type": "index",
            "_index": INDEX,
            "_id": doc.get("id"),
            "_source": doc
        })

        if len(actions) >= 500:
            helpers.bulk(es, actions)
            actions = []

if actions:
    helpers.bulk(es, actions)

print("Elasticsearch indexing completed.")

