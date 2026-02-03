# nlp_utils.py (función sincrónica)
from sentence_transformers import SentenceTransformer
from elasticsearch import Elasticsearch
import numpy as np
import math
import traceback
import json
from types import SimpleNamespace
from typing import Dict, Any, List, Tuple, Union
from pathlib import Path
import time

import os, sys

# añadir carpeta padre (project/) al sys.path para poder importar API_utils
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.API_utils import ExpertsResponse

#!Bad practice hardcoded ES and MODEL instances for dockerizartion
#ES = Elasticsearch("http://localhost:9200")
#MODEL = SentenceTransformer("sentence-transformers/allenai-specter")
#MODEL = SentenceTransformer("./hpc_search_model")

BM25_TOPN = 200
VEC_TOPN = 200
ALPHA = 0.6 #Constante usar en la combinación de scores, entre BM25(keywords, alpha) y vectorial, (embeddings, 1-alpha)
TOP_K_PER_EXPERT = 5
FINAL_TOP_EXPERTS = 10
INDEX = "merits"

ES_URL = os.environ.get("ES_HOST", "http://elasticsearch:9200")
MAX_RETRIES = 30
SLEEP_INTERVAL = 2

_es_client = None

def get_es_client():
    global _es_client
    if _es_client is not None:
        return _es_client

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            es = Elasticsearch(ES_URL)
            if es.ping():
                print("Elasticsearch is reachable")
                _es_client = es
                return _es_client
        except ConnectionError:
            pass

        print(f"Waiting for Elasticsearch ({attempt}/{MAX_RETRIES})...")
        time.sleep(SLEEP_INTERVAL)

    raise RuntimeError("Elasticsearch is not reachable after multiple retries")

MODEL_PATH = os.getenv(
    "MODEL_PATH",
    os.path.join(
        os.path.dirname(__file__),  # project_root/app
        "..",                       # project_root
        "models",
        "hpc_search_model"
    )
)

_model = None

def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_PATH)
    return _model


def safe_to_dict(obj):
    # convierte ObjectApiResponse o dict a dict puro
    if obj is None:
        return None
    # algunos clientes devuelven ObjectApiResponse con to_dict()
    if hasattr(obj, "to_dict") and callable(getattr(obj, "to_dict")):
        return obj.to_dict()
    # otras versiones ya devuelven dict
    if isinstance(obj, dict):
        return obj
    # fallback: intentar convertir vía .body o .raw si existe
    if hasattr(obj, "body"):
        try:
            return obj.body
        except Exception:
            pass
    if hasattr(obj, "raw"):
        try:
            return obj.raw
        except Exception:
            pass
    # si no sabemos, devolver str()
    return {"_unserializable_object": str(obj)}

def safe_print_response(res):
    data = safe_to_dict(res)
    print(json.dumps(data, indent=2, ensure_ascii=False)[:20000])  # truncar salida larga

# Uso:
# res = es.search(index="merits", body=body)
# safe_print_response(res)

def quick_check():
    # check Elasticsearch
    try:
        es = get_es_client()
        print("Ping ES:", es.ping())
    except Exception as e:
        print("ES ping failed:", e)

    # check model
    try:
        model = get_model()
        sample = "test"
        v = model.encode(sample)
        print("Embedding length:", len(v))
    except Exception as e:
        print("Model encode failed:", e)

def _bm25_search(prompt, es, size=BM25_TOPN):
    """
    BM25 keyword-based search with automatic fuzziness.
    This allows minor spelling mistakes (edit distance tolerance).
    """
    body = {
        "size": size,
        "query": {
            "multi_match": {
                "query": prompt,
                "fields": ["title^3", "abstract", "category^2"],
                "type": "best_fields",
                "fuzziness": "AUTO"
            }
        }
    }

    res = es.search(index=INDEX, body=body)
    return res.get("hits", {}).get("hits", [])


def _knn_search(query_vector, es, k=VEC_TOPN):
    """
    Intenta knn nativo (sintaxis ES8). Si falla o devuelve vacío,
    hace fallback a script_score (cosineSimilarity).
    """
    # Intento knn nativo (sintaxis correcta)
    try:
        body_knn = {
            "size": k,
            "query": {
                "knn": {
                    "field": "embedding",
                    "query_vector": query_vector,
                    "k": k
                }
            }
        }
        res = es.search(index=INDEX, body=body_knn)
        d = safe_to_dict(res)
        hits = d.get("hits", {}).get("hits", [])
        if hits:

            return hits
        
    except Exception as exc:
        print("knn native failed:", repr(exc))

    # Fallback script_score con cosineSimilarity
    try:
        body_script = {
            "size": k,
            "query": {
                "script_score": {
                    "query": {"match_all": {}},
                    "script": {
                        "source": "cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                        "params": {"query_vector": query_vector}
                    }
                }
            }
        }
        res2 = es.search(index=INDEX, body=body_script)
        d2 = safe_to_dict(res2)

        return d2.get("hits", {}).get("hits", [])
    
    except Exception as exc2:
        print("vector fallback failed:", repr(exc2))

        return []

def _min_max_normalize(values):
    if not values:
        return []
    arr = np.array(values, dtype=float)
    mn, mx = arr.min(), arr.max()
    if math.isclose(mn, mx):
        return [0.5] * len(arr)
    return ((arr - mn) / (mx - mn)).tolist()

def find_relevant_experts(prompt: str, debug: bool = False) -> Dict[str, Dict[str, Union[float, List[Tuple[Any, float, str]]]]]:
    """
    Igual que la versión anterior pero SIN consultas a la base de datos:
    construye los objetos de mérito a partir de hit['_source'] devueltos por Elasticsearch.

    Devuelve:
      { expert_id: { "relevance": float, "merits": [(merit_obj(NS), score, match_type), ...] } }
    """
    # 1) embedding del prompt

    model = get_model()
    es = get_es_client()

    qvec = model.encode(prompt).tolist()

    # 2) Candidate generation: BM25 + kNN (knn tiene fallback interno a script_score)
    bm25_hits = _bm25_search(prompt, es=es)
    try:
        knn_hits = _knn_search(qvec, es=es)
    except Exception:
        knn_hits = []

    if debug:
        print(f"BM25 hits: {len(bm25_hits)}, kNN hits: {len(knn_hits)}")

    # 3) construir maps por docid
    candidates = {}
    bm25_map = {}
    vec_map = {}

    for h in bm25_hits:
        docid = str(h["_id"])
        score = float(h.get("_score", 0.0))
        bm25_map[docid] = score
        if docid not in candidates:
            candidates[docid] = {"doc": h["_source"], "bm25_score": score, "vec_score": None}

    for h in knn_hits:
        docid = str(h["_id"])
        score = float(h.get("_score", 0.0))
        vec_map[docid] = score
        if docid not in candidates:
            candidates[docid] = {"doc": h["_source"], "bm25_score": None, "vec_score": score}
        else:
            candidates[docid]["vec_score"] = score

    if not candidates:
        if debug:
            print("No candidates found.")
        return {}

    # 4) normalizar scores por docid
    bm25_keys = list(bm25_map.keys())
    vec_keys  = list(vec_map.keys())
    bm25_vals = [bm25_map[k] for k in bm25_keys] if bm25_keys else []
    vec_vals  = [vec_map[k]  for k in vec_keys]  if vec_keys else []

    bm25_norm_vals = _min_max_normalize(bm25_vals)
    vec_norm_vals  = _min_max_normalize(vec_vals)

    bm25_norm_map = dict(zip(bm25_keys, bm25_norm_vals)) if bm25_keys else {}
    vec_norm_map  = dict(zip(vec_keys, vec_norm_vals))  if vec_keys  else {}

    for docid, v in candidates.items():
        v["bm25_norm"] = bm25_norm_map.get(docid, 0.0)
        v["vec_norm"]  = vec_norm_map.get(docid, 0.0)
        v["combined_score"] = ALPHA * v["bm25_norm"] + (1.0 - ALPHA) * v["vec_norm"]

    if debug:
        sample = list(candidates.items())[:8]
        print("\nSample candidates (docid, title, bm25, vec, combined):")
        for docid, v in sample:
            title = (v["doc"].get("title_or") or v["doc"].get("title") or "").strip()
            if len(title) > 60:
                title = title[:57] + "..."
            bm25_val = v.get("bm25_score") or 0.0
            vec_val = v.get("vec_score") or 0.0
            combined_val = v.get("combined_score") or 0.0
            print(f"- {str(docid):>5s} | {title:<60s} | bm25={bm25_val:.3f} | vec={vec_val:.3f} -> combined={combined_val:.3f}")

    # 5) agregación por expert usando solo _source de ES
    expert_map: Dict[str, List[Tuple[Any, float, str]]] = {}
    for docid, v in candidates.items():
        src = v["doc"]
        combined = float(v["combined_score"])
        bm25_norm = v.get("bm25_norm", 0.0)
        vec_norm = v.get("vec_norm", 0.0)

        # determinar match_type
        if bm25_norm > 0 and vec_norm > 0:
            match_type = "both"
        elif bm25_norm > 0:
            match_type = "keywords"
        elif vec_norm > 0:
            match_type = "vector"
        else:
            match_type = "none"

        # construir un objeto ligero de mérito desde _source (atributos que espera ExpertsResponse)
        merit_obj = SimpleNamespace(
            id = int(docid) if docid.isdigit() else None,
            title = src.get("title"),
            title_en = src.get("title_en"),
            title_or = src.get("title_or") or src.get("title"),
            abstract = src.get("abstract"),
            url = src.get("url"),
            pub_date = src.get("pub_date"),
            partner = src.get("partner"),
            category = src.get("category"),
            type = src.get("type")
        )

        expert_ids = src.get("expert_ids") or []
        if isinstance(expert_ids, str):
            expert_ids = [expert_ids]

        for eid in expert_ids:
            expert_map.setdefault(eid, []).append((merit_obj, combined, match_type))

    if not expert_map:
        if debug:
            print("No experts after aggregation.")
        return {}

    # 6) calcular relevance por experto y mantener top-K merits
    experts_out: Dict[str, Dict[str, Union[float, List[Tuple[Any, float, str]]]]] = {}
    for eid, merits in expert_map.items():
        sorted_merits = sorted(merits, key=lambda t: -t[1])
        top_merits = sorted_merits[:TOP_K_PER_EXPERT]
        total_score = sum(t[1] for t in top_merits)
        experts_out[eid] = {"relevance": float(total_score), "merits": top_merits}

    # 7) ordenar y recortar a FINAL_TOP_EXPERTS
    ordered = sorted(experts_out.items(), key=lambda kv: -kv[1]["relevance"])[:FINAL_TOP_EXPERTS]
    final_dict = {eid: data for eid, data in ordered}

    if debug:
        print("\nFinal experts (top):")
        for eid, data in final_dict.items():
            print(f"  {eid:>10s} -> relevance={data['relevance']:.3f}  merits={len(data['merits'])}")

    return final_dict





if __name__ == "__main__":
    res = find_relevant_experts("optimización entrenamiento distribuido GPUs", debug=True)
    """print("Experts returned:", len(res))
    for r in res:
        print(r["expert_id"], r["score"])"""

    resp = ExpertsResponse(res)
    out = resp.to_dict()
    print(json.dumps(out, indent=2, ensure_ascii=False)[:4000])
