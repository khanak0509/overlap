import hashlib
from functools import lru_cache
from typing import Literal, TypeVar

import numpy as np
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable
from langchain_ollama import ChatOllama, OllamaEmbeddings
from pydantic import BaseModel
from sqlmodel import Session

from app.config import get_settings
from app.models import Embedding

Role = Literal["gen", "judge"]
T = TypeVar("T", bound=BaseModel)

_overrides: dict[str, object] = {}


def override(role: str, model: object) -> None:
    _overrides[role] = model


def clear_overrides() -> None:
    _overrides.clear()


@lru_cache(maxsize=16)
def _ollama_chat(model: str, temperature: float) -> ChatOllama:
    s = get_settings()
    return ChatOllama(
        model=model,
        base_url=s.ollama_base_url,
        temperature=temperature,
        num_ctx=s.num_ctx,
        keep_alive=s.keep_alive,
        reasoning=False,
        client_kwargs={"timeout": s.llm_timeout_s},
    )


def chat(role: Role = "gen", temperature: float = 0.2) -> BaseChatModel:
    if role in _overrides:
        return _overrides[role]  # type: ignore[return-value]
    s = get_settings()
    return _ollama_chat(s.gen_model if role == "gen" else s.judge_model, temperature)


def structured[T: BaseModel](schema: type[T], role: Role = "gen", temperature: float = 0.2) -> Runnable:
    key = f"{role}:{schema.__name__}"
    if key in _overrides:
        return _overrides[key]  # type: ignore[return-value]
    model = chat(role, temperature)
    return model.with_structured_output(schema, method="json_schema").with_retry(stop_after_attempt=2)


@lru_cache(maxsize=1)
def _embedder() -> OllamaEmbeddings:
    s = get_settings()
    return OllamaEmbeddings(model=s.embed_model, base_url=s.ollama_base_url)


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


def embed_many(s: Session, items: dict[str, str], kind: Literal["query", "document"] = "document") -> dict:
    if "embed" in _overrides:
        fn = _overrides["embed"]
        return {k: np.asarray(fn(v), dtype=np.float32) for k, v in items.items()}  # type: ignore[operator]
    model = get_settings().embed_model
    prefix = "search_query: " if kind == "query" else "search_document: "
    out: dict[str, np.ndarray] = {}
    missing: dict[str, str] = {}
    for key, text in items.items():
        row = s.get(Embedding, key)
        if row and row.text_hash == _hash(prefix + text) and row.model == model:
            out[key] = np.asarray(row.vector, dtype=np.float32)
        else:
            missing[key] = text
    if missing:
        keys = list(missing)
        vectors = _embedder().embed_documents([prefix + missing[k] for k in keys])
        for key, vec in zip(keys, vectors, strict=True):
            row = s.get(Embedding, key) or Embedding(key=key, model=model, text_hash="")
            row.model, row.text_hash, row.vector = model, _hash(prefix + missing[key]), list(vec)
            s.add(row)
            out[key] = np.asarray(vec, dtype=np.float32)
        s.commit()
    return out
