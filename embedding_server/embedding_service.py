import argparse
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from transformers import AutoModel, AutoTokenizer

DEFAULT_MODEL_NAME = "Qwen/Qwen3-Embedding-0.6B"
DEFAULT_COLLECTION_NAME = "default"
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8300
DEFAULT_MAX_LENGTH = 4096
DEFAULT_TOP_K = 3
DEFAULT_QUERY_TASK_DESCRIPTION = (
    "Given a tool-use step description and the currently available state, retrieve the most relevant tools."
)


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1)
    normalize: bool
    input_type: str
    task_description: str | None


class DocumentRecord(BaseModel):
    id: str
    text: str
    metadata: dict[str, Any]


class SearchRequest(BaseModel):
    query: str
    top_k: int = DEFAULT_TOP_K
    normalize: bool
    task_description: str = DEFAULT_QUERY_TASK_DESCRIPTION
    collection: str = DEFAULT_COLLECTION_NAME


class CollectionIndexRequest(BaseModel):
    collection: str = DEFAULT_COLLECTION_NAME
    documents: list[DocumentRecord] = Field(min_length=1)
    normalize: bool


class RetrieveRequest(BaseModel):
    query: str
    top_k: int = DEFAULT_TOP_K
    normalize: bool
    task_description: str = DEFAULT_QUERY_TASK_DESCRIPTION
    collection: str = DEFAULT_COLLECTION_NAME
    documents: list[DocumentRecord] | None = None


def last_token_pool(last_hidden_state: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
    left_padding = bool((attention_mask[:, -1].sum() == attention_mask.shape[0]).item())

    if left_padding:
        return last_hidden_state[:, -1]

    sequence_lengths = attention_mask.sum(dim=1) - 1
    batch_size = last_hidden_state.shape[0]
    return last_hidden_state[
        torch.arange(batch_size, device=last_hidden_state.device),
        sequence_lengths,
    ]


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    safe_norms = np.clip(norms, a_min=1e-12, a_max=None)
    return vectors / safe_norms


def build_logger() -> logging.Logger:
    logger = logging.getLogger("embedding_service")
    if logger.handlers:
        return logger
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    return logger


def format_query(task_description: str, query: str) -> str:
    return f"Instruct: {task_description}\nQuery:{query}"


class EmbeddingRuntime:
    def __init__(
        self,
        model_name: str,
        device: str,
        dtype_name: str,
        max_length: int,
    ) -> None:
        self.logger = build_logger()
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self.dtype = self._resolve_dtype(dtype_name)
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_name,
            trust_remote_code=True,
            padding_side="left",
        )
        self.model = AutoModel.from_pretrained(
            model_name,
            torch_dtype=self.dtype,
            trust_remote_code=True,
        ).to(device)
        self.model.eval()
        self.collections: dict[str, dict[str, Any]] = {}

    def _resolve_dtype(self, dtype_name: str) -> torch.dtype:
        mapping = {
            "float16": torch.float16,
            "bfloat16": torch.bfloat16,
            "float32": torch.float32,
        }
        if dtype_name not in mapping:
            raise ValueError(f"Unsupported dtype: {dtype_name}")
        return mapping[dtype_name]

    def encode(
        self,
        texts: list[str],
        normalize: bool,
        input_type: str,
        task_description: str | None,
    ) -> np.ndarray:
        cleaned = [str(text).strip() for text in texts]
        if any(not text for text in cleaned):
            raise ValueError("texts must not contain empty strings")

        if input_type not in {"query", "document"}:
            raise ValueError("input_type must be either 'query' or 'document'")

        if input_type == "query":
            instruction = str(task_description or "").strip() or DEFAULT_QUERY_TASK_DESCRIPTION
            model_inputs = [format_query(instruction, text) for text in cleaned]
        else:
            model_inputs = cleaned

        tokenized = self.tokenizer(
            model_inputs,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        )
        tokenized = {key: value.to(self.device) for key, value in tokenized.items()}

        with torch.inference_mode():
            outputs = self.model(**tokenized)
            pooled = last_token_pool(outputs.last_hidden_state, tokenized["attention_mask"])

        embeddings = pooled.detach().float().cpu().numpy()
        if normalize:
            embeddings = l2_normalize(embeddings)
        return embeddings

    def reindex_collection(
        self,
        collection: str,
        documents: list[DocumentRecord],
        normalize: bool,
    ) -> dict[str, Any]:
        ids = [document.id for document in documents]
        if len(ids) != len(set(ids)):
            raise ValueError("document ids must be unique")

        texts = [document.text for document in documents]
        embeddings = self.encode(
            texts,
            normalize=normalize,
            input_type="document",
            task_description=None,
        )
        self.collections[collection] = {
            "ids": ids,
            "texts": texts,
            "metadata": [document.metadata for document in documents],
            "embeddings": embeddings,
            "normalized": normalize,
        }
        return {
            "collection": collection,
            "count": len(documents),
            "dimension": int(embeddings.shape[1]),
            "normalized": normalize,
        }

    def search_collection(
        self,
        collection: str,
        query: str,
        top_k: int,
        normalize: bool,
        task_description: str,
    ) -> list[dict[str, Any]]:
        index = self.collections.get(collection)
        if not index:
            raise ValueError(f"collection is empty: {collection}")

        cleaned_query = str(query).strip()
        if not cleaned_query:
            raise ValueError("query must not be empty")

        query_embedding = self.encode(
            [cleaned_query],
            normalize=normalize,
            input_type="query",
            task_description=task_description,
        )[0]
        scores = index["embeddings"] @ query_embedding
        limit = max(1, min(int(top_k), len(index["ids"])))
        ranked_indices = np.argsort(-scores)[:limit]

        return [
          {
              "id": index["ids"][index_id],
              "score": float(scores[index_id]),
              "text": index["texts"][index_id],
              "metadata": index["metadata"][index_id],
          }
          for index_id in ranked_indices
        ]

    def dump_index(self, output_path: Path) -> dict[str, Any]:
        payload = {}
        for collection, index in self.collections.items():
            payload[collection] = {
                "ids": index["ids"],
                "texts": index["texts"],
                "metadata": index["metadata"],
                "embeddings": index["embeddings"].tolist(),
                "normalized": index["normalized"],
            }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return {"path": str(output_path), "collections": list(self.collections.keys())}

    def load_index(self, input_path: Path) -> dict[str, Any]:
        payload = json.loads(input_path.read_text(encoding="utf-8"))
        loaded_collections: dict[str, dict[str, Any]] = {}

        for collection, source in payload.items():
            ids = source.get("ids", [])
            texts = source.get("texts", [])
            metadata = source.get("metadata", [])
            embeddings = np.asarray(source.get("embeddings", []), dtype=np.float32)
            normalized = bool(source.get("normalized", True))

            if not ids or not texts or embeddings.size == 0:
                raise ValueError(f"index file is invalid or empty for collection: {collection}")

            if len(ids) != len(texts) or len(ids) != len(metadata) or len(ids) != len(embeddings):
                raise ValueError(f"index file has inconsistent lengths for collection: {collection}")

            loaded_collections[collection] = {
                "ids": list(ids),
                "texts": list(texts),
                "metadata": list(metadata),
                "embeddings": embeddings,
                "normalized": normalized,
            }

        self.collections = loaded_collections
        return {
            "path": str(input_path),
            "collections": list(self.collections.keys()),
        }


def create_app(runtime: EmbeddingRuntime) -> FastAPI:
    app = FastAPI(title="Embedding Retrieval Service")
    app.state.runtime = runtime
    app.state.logger = runtime.logger

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        return {
            "ok": True,
            "model_name": runtime.model_name,
            "device": runtime.device,
            "dtype": str(runtime.dtype),
            "collections": {
                name: len(index["ids"]) for name, index in runtime.collections.items()
            },
        }

    @app.post("/embed")
    def embed(request: EmbedRequest) -> dict[str, Any]:
        try:
            embeddings = runtime.encode(
                request.texts,
                normalize=request.normalize,
                input_type=request.input_type,
                task_description=request.task_description,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return {
            "model": runtime.model_name,
            "count": len(request.texts),
            "dimension": int(embeddings.shape[1]),
            "embeddings": embeddings.tolist(),
        }

    @app.post("/index")
    def index_documents(request: CollectionIndexRequest) -> dict[str, Any]:
        try:
            return runtime.reindex_collection(
                collection=request.collection,
                documents=request.documents,
                normalize=request.normalize,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/search")
    def search(request: SearchRequest) -> dict[str, Any]:
        try:
            results = runtime.search_collection(
                collection=request.collection,
                query=request.query,
                top_k=request.top_k,
                normalize=request.normalize,
                task_description=request.task_description,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return {
            "collection": request.collection,
            "query": request.query,
            "top_k": request.top_k,
            "results": results,
        }

    @app.post("/retrieve")
    def retrieve(request: RetrieveRequest) -> dict[str, Any]:
        try:
            if request.documents is not None:
                runtime.reindex_collection(
                    collection=request.collection,
                    documents=request.documents,
                    normalize=request.normalize,
                )

            results = runtime.search_collection(
                collection=request.collection,
                query=request.query,
                top_k=request.top_k,
                normalize=request.normalize,
                task_description=request.task_description,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return {
            "collection": request.collection,
            "query": request.query,
            "top_k": request.top_k,
            "results": results,
        }

    @app.post("/index/save")
    def save_index(payload: dict[str, Any]) -> dict[str, Any]:
        path_value = str(payload.get("path", "")).strip()
        if not path_value:
            raise HTTPException(status_code=400, detail="path is required")

        try:
            return runtime.dump_index(Path(path_value))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/index/load")
    def load_index(payload: dict[str, Any]) -> dict[str, Any]:
        path_value = str(payload.get("path", "")).strip()
        if not path_value:
            raise HTTPException(status_code=400, detail="path is required")

        try:
            return runtime.load_index(Path(path_value))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve a text embedding model with FastAPI.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--dtype", default="float16", choices=["float16", "bfloat16", "float32"])
    parser.add_argument("--max-length", type=int, default=DEFAULT_MAX_LENGTH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    runtime = EmbeddingRuntime(
        model_name=args.model_name,
        device=args.device,
        dtype_name=args.dtype,
        max_length=args.max_length,
    )
    app = create_app(runtime)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
