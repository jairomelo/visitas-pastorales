from __future__ import annotations

import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCES_DIR = ROOT_DIR / "sources" / "transformed"
ATTRIBUTION_PATH = ROOT_DIR / "sources" / "attribution.json"
GAZETTEER_PATH = ROOT_DIR / "data" / "gazetteer" / "curatos.geojson"
PUBLIC_DATA_DIR = ROOT_DIR / "public" / "data"
CACHE_DIR = ROOT_DIR / ".cache" / "pipeline"

load_dotenv(ROOT_DIR / ".env", override=True)

THEMATIC_TAGS: dict[str, str] = {
    "cofradias": "Cofradías, hermandades y mayordomías",
    "finanzas_bienes": "Finanzas, censos, réditos y bienes",
    "escuelas_doctrina": "Escuelas, doctrina cristiana y catecismo",
    "castigos_delitos": "Castigos, azotes, delitos y disciplina",
    "aranceles_obvenciones": "Aranceles, obvenciones y derechos parroquiales",
    "gastos_profanos": "Gastos profanos, fiestas y prohibiciones",
    "liturgia_objetos": "Liturgia, sacramentos, altares y vasos sagrados",
    "clero_residencia": "Clero, residencia, vicarios y licencias",
    "afrodescendientes": "Población afrodescendiente y castas",
    "lenguas_indigenas": "Lenguas indígenas e idioma de administración",
    "gobierno_indigena": "Gobierno indígena, república, justicias y mandones",
}

SPELLING_VARIANTS: dict[str, str] = {
    "tequisitlan": "Tequisistlán",
    "tequisistlan": "Tequisistlán",
    "tequiasistlan": "Tequisistlán",
    "guamelula": "Huamelula",
    "huamelula": "Huamelula",
    "guaxolotitlan": "Guaxolotitlán",
    "huizo": "Huitzo",
    "guizo": "Huitzo",
    "nexapa": "Nexapa",
    "nexapam": "Nexapa",
    "nejapa": "Nexapa",
    "cosoliacaque": "Cosoleacaque",
    "cosoleacaque": "Cosoleacaque",
    "ortigosa": "Joseph Gregorio Alonso de Ortigosa",
    "ortigoza": "Joseph Gregorio Alonso de Ortigosa",
    "ortigaza": "Joseph Gregorio Alonso de Ortigosa",
    "megia": "Manuel María Mejía",
    "mexia": "Manuel María Mejía",
    "mejia": "Manuel María Mejía",
    "enriqyez": "Bernardo Enríquez",
    "enriquez": "Bernardo Enríquez",
    "corso": "Juan Francisco Corzo Prieto",
    "corzo": "Juan Francisco Corzo Prieto",
    "arrazate": "Agustín Antonio Arrazate",
}


def load_config() -> dict[str, str]:
    cfg: dict[str, str] = {}
    cfg_path = ROOT_DIR / "config.cfg"
    for line in cfg_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        cfg[k.strip()] = v.strip()
    return cfg


def strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def normalize_match_key(text: str) -> str:
    s = strip_accents(text).lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_json_from_text(raw: str) -> Any:
    raw = raw.strip()
    # Strip markdown code fences if present
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
    if fence:
        raw = fence.group(1).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Find first { ... } or [ ... ]
        for open_c, close_c in [("{", "}"), ("[", "]")]:
            start = raw.find(open_c)
            end = raw.rfind(close_c)
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start : end + 1])
                except json.JSONDecodeError:
                    pass
        raise


def call_chat_llm(
    *,
    role: str,  # "llm" or "verification"
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    max_tokens: int = 4096,
    cache_key: str | None = None,
    expect_json: bool = False,
) -> str:
    cfg = load_config()
    if role == "verification":
        base_url = (os.getenv("VERIFICATION_BASE_URL") or "").strip().rstrip("/")
        api_key = (os.getenv("VERIFICATION_API_KEY") or "").strip()
        model = cfg["VERIFICATION_MODEL"]
    else:
        base_url = (os.getenv("LLM_BASE_URL") or "").strip().rstrip("/")
        api_key = (os.getenv("LLM_API_KEY") or "").strip()
        model = cfg["LLM_MODEL"]

    if cache_key:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256(f"{model}|{system_prompt}|{user_prompt}".encode("utf-8")).hexdigest()[:16]
        cache_file = CACHE_DIR / f"{cache_key}_{h}.json"
        if cache_file.exists():
            return json.loads(cache_file.read_text(encoding="utf-8"))["content"]

    if not base_url or not api_key:
        raise RuntimeError(f"Missing credentials for role={role}")

    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if expect_json and role == "verification":
        payload["response_format"] = {"type": "json_object"}

    last_err: Exception | None = None
    for attempt in range(3):
        try:
            resp = httpx.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=90.0,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            if not content:
                raise ValueError("Empty LLM response content")
            if cache_key:
                cache_file.write_text(
                    json.dumps({"model": model, "content": content}, ensure_ascii=False),
                    encoding="utf-8",
                )
            return content
        except Exception as exc:
            last_err = exc
            # If response_format caused 400, retry without it
            if "response_format" in payload and attempt == 0:
                payload.pop("response_format", None)
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"LLM call failed ({model}): {last_err}")
