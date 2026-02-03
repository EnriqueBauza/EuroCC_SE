import json
from tqdm import tqdm

from elasticsearch import Elasticsearch, helpers

ES = Elasticsearch("http://localhost:9200")
INDEX = "merits"

outfile = "merits.jsonl"

with open(outfile, "w", encoding="utf-8") as f:
    # helpers.scan handles scrolling automatically
    for doc in helpers.scan(ES, index=INDEX, query={"query": {"match_all": {}}}):
        # write only the _source (or include _id if you want)
        data = doc["_source"]
        data["id"] = doc["_id"]  # optional, keep the ES id
        f.write(json.dumps(data, ensure_ascii=False) + "\n")

print(f"Exported {outfile}")