from __future__ import annotations

import importlib
import json

from pipeline.config import PUBLIC_DATA_DIR


def validate_outputs() -> None:
    corpus = json.loads((PUBLIC_DATA_DIR / "corpus.json").read_text(encoding="utf-8"))
    actors = json.loads((PUBLIC_DATA_DIR / "actors.json").read_text(encoding="utf-8"))
    places = json.loads((PUBLIC_DATA_DIR / "places.geojson").read_text(encoding="utf-8"))
    meta = json.loads((PUBLIC_DATA_DIR / "vector-meta.json").read_text(encoding="utf-8"))
    questions = json.loads((PUBLIC_DATA_DIR / "questions.json").read_text(encoding="utf-8"))
    bin_size = (PUBLIC_DATA_DIR / "vectors.bin").stat().st_size

    docs = corpus["documents"]
    assert len(docs) == 9, f"Expected 9 docs, got {len(docs)}"
    chunks = {c["chunk_id"]: c for d in docs for c in d["chunks"]}
    assert all(c["verbatim_text"].strip() and c["normalized_text"].strip() for c in chunks.values())
    assert bin_size == len(chunks) * 1024, f"vectors.bin size mismatch: {bin_size}"
    assert meta["count"] == len(chunks)
    assert meta["dims"] == 1024

    for actor in actors["actors"]:
        for m in actor["mentions"]:
            assert m["chunk_id"] in chunks
            assert m["folio"] == chunks[m["chunk_id"]]["folio_label"]

    total_bytes = sum(p.stat().st_size for p in PUBLIC_DATA_DIR.iterdir() if p.is_file())
    print(
        f"[pipeline.build] Validated: {len(docs)} docs, {len(chunks)} chunks, "
        f"{len(actors['actors'])} actors, {len(places['features'])} places, "
        f"{len(questions['questions'])} questions. Total public/data size: {total_bytes / 1024:.1f} KB"
    )
    assert total_bytes < 2 * 1024 * 1024, "public/data exceeds 2 MB limit!"


def main() -> None:
    importlib.import_module("pipeline.01_parse_and_chunk").main()
    importlib.import_module("pipeline.02_extract_entities").main()
    importlib.import_module("pipeline.03_build_embeddings").main()
    validate_outputs()


if __name__ == "__main__":
    main()
