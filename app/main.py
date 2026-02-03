from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import traceback

from app.ES_engine import find_relevant_experts, get_es_client, get_model
from app.API_utils import ExpertsResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---------- startup ----------
    es = get_es_client()
    if not es.ping():
        raise RuntimeError("Elasticsearch is not reachable")

    model = get_model()
    _ = model.encode("startup check")

    print("Startup checks passed")

    yield  # Application runs here

    # ---------- shutdown ----------
    print("Application shutting down")


app = FastAPI(
    title="Expert Search API",
    version="1.0",
    lifespan=lifespan,
)

# Ajusta allow_origins cuando lo despliegues en producción
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # o ["https://tu-wordpress.com"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def healthcheck():
    """
    Endpoint simple para comprobar que el servicio está vivo.
    """
    return {"status": "ok"}


@app.get("/search/{prompt}")
def search(prompt: str):
    """
    Endpoint principal de búsqueda.
    Devuelve expertos relevantes usando Elasticsearch + embeddings.
    """
    try:
        results = find_relevant_experts(prompt, debug=False)
        response = ExpertsResponse(results)
        return response.to_dict()

    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
            "traceback": traceback.format_exc(),
        }
