from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx
import numpy as np

from pipeline.config import PUBLIC_DATA_DIR, load_config

SAMPLE_QUESTIONS: list[dict[str, Any]] = [
    {
        "id": "q-cofradias-prestamos",
        "question": "¿Cómo administraban las cofradías sus fondos, préstamos a réditos, fiados y deudores?",
        "author_focus": "Laura Machuca / Huemac Escalona / Selene García",
        "thematic_tag": "finanzas_bienes",
        "query": "dinero prestado réditos censo principal deudores cofradías fiado arca",
    },
    {
        "id": "q-ganado-cofradias",
        "question": "¿Qué problemas reportaban las visitas sobre haciendas de ganado y chinchorros de cofradías?",
        "author_focus": "Huemac Escalona / Laura Machuca",
        "thematic_tag": "cofradias",
        "query": "hacienda de ganado vacuno caballos chinchorros rodeo hierro mayordomos",
    },
    {
        "id": "q-gastos-profanos",
        "question": "¿Por qué prohibió el obispo gastos profanos, pólvora, comelitonas y velorios nocturnos?",
        "author_focus": "Huemac Escalona / Marta Martín",
        "thematic_tag": "gastos_profanos",
        "query": "gastos profanos pólvora almuerzos comidas refrescos comelitonas velar difuntos",
    },
    {
        "id": "q-azotes-castigos",
        "question": "¿Por qué delitos se aplicaban azotes a los indígenas y quién los ejecutaba?",
        "author_focus": "Marta Martín / Huemac Escalona",
        "thematic_tag": "castigos_delitos",
        "query": "azotes castigo delitos embriaguez idolatrías topil picota alcalde mayor",
    },
    {
        "id": "q-escuelas-castellano",
        "question": "¿Cómo funcionaban las escuelas de primeras letras y castellano y el pago a maestros?",
        "author_focus": "Laura Machuca / Marta Martín / Selene García",
        "thematic_tag": "escuelas_doctrina",
        "query": "escuelas de niños castellanos maestros salario enseñanza doctrina cristiana catecismo",
    },
    {
        "id": "q-aranceles-obvenciones",
        "question": "¿Qué aranceles, obvenciones, sinodales y derechos de matrimonio se cobraban por castas?",
        "author_focus": "Álvaro Alcántara / Laura Machuca / Marta Martín",
        "thematic_tag": "aranceles_obvenciones",
        "query": "arancel obvenciones sinodales derechos parroquiales españoles mestizos negros mulatos chinos",
    },
    {
        "id": "q-lenguas-indigenas",
        "question": "¿Qué exigencias lingüísticas existían sobre idioma mexicano, zapoteco y vicarios?",
        "author_focus": "Marta Martín / Álvaro Alcántara",
        "thematic_tag": "lenguas_indigenas",
        "query": "idioma mexicano zapoteco nexitzo lengua vicario en idioma",
    },
    {
        "id": "q-llaves-sacristia",
        "question": "¿Quién debía custodiar las llaves del sagrario, bautisterio y vasos sagrados?",
        "author_focus": "Marta Martín / Laura Machuca",
        "thematic_tag": "liturgia_objetos",
        "query": "llaves sagrario pila bautismal santos óleos vasos sagrados sacristanes plata cáliz",
    },
    {
        "id": "q-matrimonios-deposito",
        "question": "¿Cómo intervenían los curas en noviazgos prolongados, cohabitación y depósito de mujeres?",
        "author_focus": "Selene García / Laura Machuca",
        "thematic_tag": "castigos_delitos",
        "query": "tratados de casar depositar novia matrimonio viudas solteras comprar mujeres",
    },
    {
        "id": "q-gobierno-indigena",
        "question": "¿Qué papel tenían la república, justicias, mandones y principales en la publicación de autos?",
        "author_focus": "Selene García / Marta Martín",
        "thematic_tag": "gobierno_indigena",
        "query": "república justicias mandones principales gobernador alcalde publicación auto de visita",
    },
]


def fetch_embeddings(texts: list[str], model: str) -> np.ndarray:
    account_id = (os.getenv("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    api_token = (os.getenv("CLOUDFLARE_API_TOKEN") or "").strip()
    if not account_id or not api_token:
        raise RuntimeError("Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN")

    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    vectors: list[list[float]] = []
    batch_size = 16
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        last_err: Exception | None = None
        payload: dict[str, Any] | None = None
        for attempt in range(4):
            try:
                resp = httpx.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {api_token}",
                        "Content-Type": "application/json",
                    },
                    json={"text": batch},
                    timeout=60.0,
                )
                resp.raise_for_status()
                payload = resp.json()
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1.5 * (attempt + 1))
        if payload is None:
            raise RuntimeError(f"Cloudflare AI embedding failed at batch {i}: {last_err}")
        result = payload.get("result", payload)
        data = result.get("data")
        if not data or len(data) != len(batch):
            raise RuntimeError(f"Unexpected embedding response shape: {result.get('shape')}")
        vectors.extend(data)

    arr = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-12)
    return arr / norms


def quantize_int8(vecs: np.ndarray) -> tuple[np.ndarray, list[float]]:
    scales: list[float] = []
    quantized = np.zeros_like(vecs, dtype=np.int8)
    for idx in range(vecs.shape[0]):
        max_abs = float(np.max(np.abs(vecs[idx])))
        scale = max_abs / 127.0 if max_abs > 1e-12 else 1e-6
        scales.append(round(scale, 8))
        quantized[idx] = np.clip(np.round(vecs[idx] / scale), -127, 127).astype(np.int8)
    return quantized, scales


def main() -> None:
    cfg = load_config()
    emb_model = cfg["EMBEDDING_MODEL"]
    corpus = json.loads((PUBLIC_DATA_DIR / "corpus.json").read_text(encoding="utf-8"))
    docs = corpus["documents"]

    chunk_records: list[dict[str, Any]] = []
    texts: list[str] = []
    for doc in docs:
        for c in doc["chunks"]:
            chunk_records.append({
                "chunk_id": c["chunk_id"],
                "doc_id": doc["doc_id"],
                "curato": doc["curato"],
                "curato_display": doc["curato_display"],
                "year": doc["year"],
                "section_title": c["section_title"],
                "folio_label": c["folio_label"],
                "thematic_tags": c["thematic_tags"],
            })
            texts.append(
                f"Curato: {doc['curato_display']} ({doc['year']}). Sección: {c['section_title']}.\n"
                f"{c['normalized_text']}"
            )

    print(f"[03_build_embeddings] Computing {len(texts)} embeddings with {emb_model}...")
    vecs = fetch_embeddings(texts, emb_model)
    assert vecs.shape == (len(chunk_records), 1024), f"Unexpected shape {vecs.shape}"

    quantized, scales = quantize_int8(vecs)
    bin_path = PUBLIC_DATA_DIR / "vectors.bin"
    bin_path.write_bytes(quantized.tobytes())

    # Cross-curato cosine similarity (top-5 related passages from other documents)
    sim_matrix = vecs @ vecs.T
    related: dict[str, list[dict[str, Any]]] = {}
    for i, rec in enumerate(chunk_records):
        sims = sim_matrix[i]
        candidates: list[tuple[float, int]] = []
        for j, other in enumerate(chunk_records):
            if other["doc_id"] != rec["doc_id"]:
                candidates.append((float(sims[j]), j))
        candidates.sort(key=lambda x: -x[0])
        related[rec["chunk_id"]] = [
            {
                "chunk_id": chunk_records[j]["chunk_id"],
                "doc_id": chunk_records[j]["doc_id"],
                "curato": chunk_records[j]["curato"],
                "curato_display": chunk_records[j]["curato_display"],
                "year": chunk_records[j]["year"],
                "section_title": chunk_records[j]["section_title"],
                "folio_label": chunk_records[j]["folio_label"],
                "score": round(score, 4),
            }
            for score, j in candidates[:5]
        ]

    meta = {
        "model": emb_model,
        "dims": 1024,
        "count": len(chunk_records),
        "quantization": "int8-per-vector",
        "chunks": [
            {
                "chunk_id": rec["chunk_id"],
                "doc_id": rec["doc_id"],
                "scale": scales[i],
            }
            for i, rec in enumerate(chunk_records)
        ],
        "related": related,
    }
    (PUBLIC_DATA_DIR / "vector-meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Embed sample questions and attach top-3 verified passage recommendations
    q_vecs = fetch_embeddings([q["query"] for q in SAMPLE_QUESTIONS], emb_model)
    q_sims = q_vecs @ vecs.T
    questions_out = []
    for qi, q in enumerate(SAMPLE_QUESTIONS):
        ranked = sorted(
            [(float(q_sims[qi, j]), j) for j in range(len(chunk_records))],
            key=lambda x: -x[0],
        )
        top_matches = [
            {
                "chunk_id": chunk_records[j]["chunk_id"],
                "doc_id": chunk_records[j]["doc_id"],
                "curato": chunk_records[j]["curato"],
                "year": chunk_records[j]["year"],
                "folio_label": chunk_records[j]["folio_label"],
                "score": round(score, 4),
            }
            for score, j in ranked[:3]
        ]
        questions_out.append({**q, "top_chunks": top_matches})

    (PUBLIC_DATA_DIR / "questions.json").write_text(
        json.dumps({"questions": questions_out}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        f"[03_build_embeddings] Wrote vectors.bin ({bin_path.stat().st_size} bytes), "
        f"vector-meta.json, and {len(questions_out)} questions.json."
    )


if __name__ == "__main__":
    main()
