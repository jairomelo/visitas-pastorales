from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import re
from typing import Any

from pipeline.config import (
    GAZETTEER_PATH,
    PUBLIC_DATA_DIR,
    THEMATIC_TAGS,
    call_chat_llm,
    extract_json_from_text,
    normalize_match_key,
)

# Deterministic keyword rules to guarantee recall on core thematic axes from docs/campos, base Datos.md
TAG_KEYWORDS: dict[str, list[str]] = {
    "cofradias": ["cofradía", "cofradias", "hermandad", "mayordomo", "mayordomos", "advocación"],
    "finanzas_bienes": [
        "réditos", "censo", "principal", "principales", "fiado", "deudor", "deudores",
        "ganado", "hacienda", "rancho", "arca", "alcabala", "pesos", "reales", "dinero",
    ],
    "escuelas_doctrina": [
        "escuela", "escuelas", "maestro", "doctrina", "catecismo", "cathesismo", "niños", "niñas",
        "castellano", "castellanos", "primeras letras",
    ],
    "castigos_delitos": [
        "azote", "azotes", "castigo", "castigar", "excomunión", "multa", "embriaguez",
        "embriagan", "idolatría", "idolatrías", "abusiones", "delito", "picota", "cárcel",
    ],
    "aranceles_obvenciones": [
        "arancel", "obvención", "obvenciones", "derechos parroquiales", "sinodales", "estipendio",
        "limosna", "ofrenda", "ofrendas", "ración", "primicias",
    ],
    "gastos_profanos": [
        "gastos profanos", "pólvora", "almuerzo", "almuerzos", "comelitonas", "comidas",
        "refrescos", "convite", "combite", "velorios", "velar a los difuntos", "bailes",
    ],
    "liturgia_objetos": [
        "cáliz", "patena", "copón", "sagrario", "baptisterio", "pila bautismal", "santos óleos",
        "ornamentos", "retablo", "imágenes", "ymagenes", "viático", "extremaunción", "sacramento",
        "confesionario", "llaves", "cerradura", "plata", "alhajas",
    ],
    "clero_residencia": [
        "resida", "residan", "residencia", "ausencia", "ausente", "vicario", "vicarios",
        "cura interino", "coadjutor", "licencia", "fray", "presbítero",
    ],
    "afrodescendientes": ["negros", "mulatos", "pardos", "chinos", "mestizos"],
    "lenguas_indigenas": ["mexicano", "zapoteco", "nexitzo", "idioma", "en idioma", "lengua"],
    "gobierno_indigena": [
        "república", "repúblicas", "justicias", "gobernador", "alcalde", "mandones",
        "principales", "topil", "topiles", "escribano de república", "fiscal",
    ],
}

CANONICAL_ACTOR_MAP: dict[str, tuple[str, str, str, str | None]] = {
    "ortigosa": ("joseph-gregorio-alonso-de-ortigosa", "Joseph Gregorio Alonso de Ortigosa", "Obispo de Antequera (Oaxaca)", "secular"),
    "ortigoza": ("joseph-gregorio-alonso-de-ortigosa", "Joseph Gregorio Alonso de Ortigosa", "Obispo de Antequera (Oaxaca)", "secular"),
    "ortigaza": ("joseph-gregorio-alonso-de-ortigosa", "Joseph Gregorio Alonso de Ortigosa", "Obispo de Antequera (Oaxaca)", "secular"),
    "manuel maria mejia": ("manuel-maria-mejia", "Manuel María Mejía", "Prosecretario y notario de visita", "secular"),
    "manuel maria megia": ("manuel-maria-mejia", "Manuel María Mejía", "Prosecretario y notario de visita", "secular"),
    "manuel maria mexia": ("manuel-maria-mejia", "Manuel María Mejía", "Prosecretario y notario de visita", "secular"),
    "bernardo enriquez": ("bernardo-enriquez", "Bernardo Enríquez", "Provisor, secretario y notario de visita", "secular"),
    "bernardo enriqyez": ("bernardo-enriquez", "Bernardo Enríquez", "Provisor, secretario y notario de visita", "secular"),
    "juan francisco corzo prieto": ("juan-francisco-corzo-prieto", "Juan Francisco Corzo Prieto", "Cura del curato de Tequisistlán", "secular"),
    "juan francisco corso prieto": ("juan-francisco-corzo-prieto", "Juan Francisco Corzo Prieto", "Cura del curato de Tequisistlán", "secular"),
    "agustin antonio de arrazate": ("agustin-antonio-arrazate", "Agustín Antonio de Arrazate", "Cura beneficiado y juez eclesiástico de Huamelula", "secular"),
    "agustin antonio arrazate": ("agustin-antonio-arrazate", "Agustín Antonio de Arrazate", "Cura beneficiado y juez eclesiástico de Huamelula", "secular"),
}


def verify_quote_in_text(quote: str, verbatim: str) -> str | None:
    if not quote or len(quote.strip()) < 3:
        return None
    q = quote.strip()
    if q in verbatim:
        return q
    # Whitespace-collapsed match returning actual verbatim slice
    ws_pattern = r"\s+".join(re.escape(part) for part in q.split())
    m = re.search(ws_pattern, verbatim, flags=re.IGNORECASE)
    if m:
        return verbatim[m.start() : m.end()]
    return None


def deterministic_tags_for_chunk(chunk: dict[str, Any]) -> list[str]:
    haystack = (chunk["normalized_text"] + "\n" + chunk["verbatim_text"]).lower()
    tags = []
    for tag, kws in TAG_KEYWORDS.items():
        if any(kw in haystack for kw in kws):
            tags.append(tag)
    return tags


def extract_doc_entities(doc: dict[str, Any]) -> dict[str, Any]:
    chunks_payload = [
        {
            "chunk_id": c["chunk_id"],
            "folio": c["folio_label"],
            "section": c["section_title"],
            "verbatim_text": c["verbatim_text"],
        }
        for c in doc["chunks"]
    ]

    valid_tags = ", ".join(THEMATIC_TAGS.keys())
    system_prompt = (
        "Eres un historiador especialista en Oaxaca colonial (siglo XVIII) que extrae entidades estructuradas de visitas pastorales.\n"
        "Responde ÚNICAMENTE con un objeto JSON válido con estas dos claves:\n"
        "1. \"chunk_tags\": objeto que asigna a cada chunk_id una lista de etiquetas temáticas tomadas SOLO de esta lista exacta: "
        f"[{valid_tags}].\n"
        "2. \"actors\": lista de menciones de personas históricas nombradas con nombre propio en el texto primario "
        "(obispos, curas, vicarios, notarios, mayordomos, caciques, alcaldes mayores, testadores). NO inventes personas ni uses notas editoriales. "
        "Cada elemento debe tener: {\"chunk_id\": str, \"nombre_textual\": str, \"rol\": str, "
        "\"tipo_clero\": \"secular\"|\"regular\"|\"laico\"|\"autoridad_civil\"|\"desconocido\", "
        "\"grado_academico\": str|null, \"cita_textual\": str (fragmento exacto copiado literalmente de verbatim_text que contiene el nombre)}.\n"
        "Regla crítica: \"cita_textual\" debe ser una subcadena EXACTA de verbatim_text."
    )
    user_prompt = json.dumps(
        {"doc_id": doc["doc_id"], "curato": doc["curato_display"], "chunks": chunks_payload},
        ensure_ascii=False,
    )

    try:
        raw = call_chat_llm(
            role="llm",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.05,
            max_tokens=4096,
            cache_key=f"ent_{doc['doc_id']}",
        )
        parsed = extract_json_from_text(raw)
        if not isinstance(parsed, dict):
            parsed = {}
    except Exception as exc:
        print(f"[02_extract_entities] Warning LLM extraction failed for {doc['doc_id']}: {exc}")
        parsed = {}

    return {"doc_id": doc["doc_id"], "parsed": parsed}


def unify_actors_with_verification_llm(mentions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique_names = sorted({m["nombre_textual"] for m in mentions})
    if not unique_names:
        return []

    sample_context = []
    for name in unique_names:
        roles = sorted({m["rol"] for m in mentions if m["nombre_textual"] == name})[:3]
        docs = sorted({m["curato"] for m in mentions if m["nombre_textual"] == name})
        sample_context.append({"nombre_textual": name, "roles": roles, "curatos": docs})

    system_prompt = (
        "Eres un especialista en prosopografía novohispana (Oaxaca, siglo XVIII). "
        "Unifica variantes ortográficas de una misma persona histórica (ej. Ortigosa/Ortigoza/Ortigaza, "
        "Mejía/Megía/Mexía, Enríquez/Enriqyez, Corzo/Corso, Arrazate/Arrázate, Antonio Carrión / Joseph Carrión / Antonio Joseph Carrión, "
        "Don Pedro Joseph Avendaño / Joseph Avendaño). "
        "Ten cuidado: el notario 'Manuel María Mejía/Mexía/Megía' es distinto del cura 'Fray Manuel Megía' y de 'Manuel Pío Megía'. "
        "Devuelve ÚNICAMENTE un JSON válido y compacto: {\"groups\": [{\"canonical_name\": str (sin 'Don'), \"variants\": [str], "
        "\"primary_role\": str, \"tipo_clero\": \"secular\"|\"regular\"|\"laico\"|\"autoridad_civil\"|\"desconocido\", "
        "\"grado_academico\": str|null, \"bio_note\": str (máximo 15 palabras)}]}."
    )
    user_prompt = json.dumps({"names": sample_context}, ensure_ascii=False)

    groups: list[dict[str, Any]] = []
    try:
        raw = call_chat_llm(
            role="verification",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.05,
            max_tokens=8192,
            cache_key="verify_actors_global_v2",
            expect_json=True,
        )
        parsed = extract_json_from_text(raw)
        groups = parsed.get("groups") or []
    except Exception as exc:
        print(f"[02_extract_entities] Verification model fallback: {exc}")

    # Build lookup from variant string -> canonical group
    variant_to_group: dict[str, dict[str, Any]] = {}
    for g in groups:
        cname = (g.get("canonical_name") or "").strip()
        if not cname:
            continue
        for v in g.get("variants") or [cname]:
            variant_to_group[normalize_match_key(v)] = g
        variant_to_group[normalize_match_key(cname)] = g

    # Merge mentions by canonical key (enforcing CANONICAL_ACTOR_MAP for critical colonial variants)
    actors_by_id: dict[str, dict[str, Any]] = {}

    def slugify(text: str) -> str:
        s = normalize_match_key(text)
        return re.sub(r"\s+", "-", s).strip("-")

    for m in mentions:
        nkey = normalize_match_key(m["nombre_textual"])
        # Check deterministic override first
        override = None
        for k, val in CANONICAL_ACTOR_MAP.items():
            if k in nkey and ("pio" not in nkey):
                override = val
                break

        if override:
            aid, cname, role, clero = override
            grado = m.get("grado_academico")
            bio = f"Mencionado en la documentación de visitas pastorales del obispado de Antequera (AGI, México, 2588)."
        else:
            grp = variant_to_group.get(nkey)
            cname = (grp.get("canonical_name") if grp else m["nombre_textual"]).strip()
            aid = slugify(cname)
            role = (grp.get("primary_role") if grp else m["rol"]) or m["rol"]
            clero = (grp.get("tipo_clero") if grp else m["tipo_clero"]) or "desconocido"
            grado = (grp.get("grado_academico") if grp else m.get("grado_academico"))
            bio = (grp.get("bio_note") if grp else "") or ""

        if aid not in actors_by_id:
            actors_by_id[aid] = {
                "actor_id": aid,
                "canonical_name": cname,
                "variants": set(),
                "primary_role": role,
                "tipo_clero": clero,
                "grado_academico": grado,
                "bio_note": bio,
                "mentions": [],
            }
        rec = actors_by_id[aid]
        rec["variants"].add(m["nombre_textual"])
        if not rec["grado_academico"] and m.get("grado_academico"):
            rec["grado_academico"] = m["grado_academico"]
        rec["mentions"].append({
            "doc_id": m["doc_id"],
            "doc_title": m["doc_title"],
            "curato": m["curato"],
            "year": m["year"],
            "chunk_id": m["chunk_id"],
            "folio": m["folio"],
            "section_title": m["section_title"],
            "rol": m["rol"],
            "cita_textual": m["cita_textual"],
        })

    actors_list = []
    for rec in actors_by_id.values():
        rec["variants"] = sorted(rec["variants"])
        rec["mention_count"] = len(rec["mentions"])
        rec["doc_ids"] = sorted({x["doc_id"] for x in rec["mentions"]})
        actors_list.append(rec)

    actors_list.sort(key=lambda a: (-a["mention_count"], a["canonical_name"]))
    return actors_list


def build_places_geojson(docs: list[dict[str, Any]]) -> dict[str, Any]:
    gaz = json.loads(GAZETTEER_PATH.read_text(encoding="utf-8"))
    doc_by_curato = {d["curato"]: d for d in docs}

    def slugify(text: str) -> str:
        return re.sub(r"\s+", "-", normalize_match_key(text)).strip("-")

    enriched_features = []
    for feat in gaz["features"]:
        props = dict(feat["properties"])
        name = props["curato"]
        parent = props.get("parent_curato")
        linked_doc = doc_by_curato.get(name) or (doc_by_curato.get(parent) if parent else None)

        search_terms = [name] + list(props.get("alternate_names") or [])
        norm_terms = [normalize_match_key(t) for t in search_terms if len(normalize_match_key(t)) >= 5]
        # Special short/historic terms
        if name == "Yalalag":
            norm_terms.append("yalalag")
        elif name == "Nexapa":
            norm_terms.extend(["nexapa", "nexapam"])
        elif name == "Tabaa":
            norm_terms.append("tabaa")

        term_regex = re.compile(
            r"\b(?:" + "|".join(re.escape(t) for t in sorted(set(norm_terms))) + r")\b"
        )

        mentioned_chunks = []
        actor_ids = set()
        for d in docs:
            for c in d["chunks"]:
                hay = normalize_match_key(c["normalized_text"] + " " + c["verbatim_text"])
                if term_regex.search(hay):
                    mentioned_chunks.append({
                        "doc_id": d["doc_id"],
                        "chunk_id": c["chunk_id"],
                        "folio": c["folio_label"],
                        "section_title": c["section_title"],
                    })
                    for act in c.get("actors") or []:
                        actor_ids.add(act["actor_id"])

        props["place_id"] = slugify(name)
        props["doc_id"] = linked_doc["doc_id"] if linked_doc else None
        props["doc_title"] = linked_doc["title"] if linked_doc else None
        props["visit_date"] = linked_doc["date"] if linked_doc else None
        props["visit_date_display"] = linked_doc["date_display"] if linked_doc else None
        props["year"] = linked_doc["year"] if linked_doc else None
        props["itinerary_order"] = linked_doc["itinerary_order"] if linked_doc else 99
        props["chunk_count"] = len(linked_doc["chunks"]) if (linked_doc and not parent) else len(mentioned_chunks)
        props["actor_count"] = len(actor_ids)
        props["mentioned_in_chunks"] = mentioned_chunks[:25]

        enriched_features.append({
            "type": "Feature",
            "geometry": feat["geometry"],
            "properties": props,
        })

    enriched_features.sort(key=lambda f: (f["properties"]["itinerary_order"], f["properties"]["place_type"] != "cabecera"))
    return {"type": "FeatureCollection", "features": enriched_features}


def main() -> None:
    corpus_path = PUBLIC_DATA_DIR / "corpus.json"
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    docs: list[dict[str, Any]] = corpus["documents"]

    # Extract tags and actor mentions per document in parallel
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(extract_doc_entities, docs))

    res_by_doc = {r["doc_id"]: r["parsed"] for r in results}
    verified_mentions: list[dict[str, Any]] = []

    for doc in docs:
        parsed = res_by_doc.get(doc["doc_id"]) or {}
        chunk_tags_map = parsed.get("chunk_tags") or {}
        chunk_by_id = {c["chunk_id"]: c for c in doc["chunks"]}

        for c in doc["chunks"]:
            llm_tags = [t for t in (chunk_tags_map.get(c["chunk_id"]) or []) if t in THEMATIC_TAGS]
            det_tags = deterministic_tags_for_chunk(c)
            merged_tags = sorted(set(llm_tags) | set(det_tags))
            c["thematic_tags"] = merged_tags

        for raw_act in parsed.get("actors") or []:
            cid = raw_act.get("chunk_id")
            if cid not in chunk_by_id:
                continue
            chunk = chunk_by_id[cid]
            name = (raw_act.get("nombre_textual") or "").strip()
            quote = (raw_act.get("cita_textual") or "").strip()
            if not name or len(name) < 3:
                continue
            verified_quote = verify_quote_in_text(quote, chunk["verbatim_text"])
            if not verified_quote:
                # Try verifying at least the person's name appears in verbatim_text
                verified_name = verify_quote_in_text(name, chunk["verbatim_text"])
                if not verified_name:
                    continue
                # Extract small window around name from verbatim_text
                idx = chunk["verbatim_text"].find(verified_name)
                start = max(0, idx - 40)
                end = min(len(chunk["verbatim_text"]), idx + len(verified_name) + 40)
                verified_quote = chunk["verbatim_text"][start:end].strip()

            verified_mentions.append({
                "doc_id": doc["doc_id"],
                "doc_title": doc["title"],
                "curato": doc["curato"],
                "year": doc["year"],
                "chunk_id": cid,
                "folio": chunk["folio_label"],
                "section_title": chunk["section_title"],
                "nombre_textual": name,
                "rol": (raw_act.get("rol") or "Mencionado").strip(),
                "tipo_clero": raw_act.get("tipo_clero") or "desconocido",
                "grado_academico": raw_act.get("grado_academico"),
                "cita_textual": verified_quote,
            })

    actors = unify_actors_with_verification_llm(verified_mentions)

    # Attach actor refs onto each chunk and doc
    actors_per_chunk: dict[str, list[dict[str, str]]] = {}
    for actor in actors:
        for m in actor["mentions"]:
            actors_per_chunk.setdefault(m["chunk_id"], [])
            if not any(x["actor_id"] == actor["actor_id"] for x in actors_per_chunk[m["chunk_id"]]):
                actors_per_chunk[m["chunk_id"]].append({
                    "actor_id": actor["actor_id"],
                    "canonical_name": actor["canonical_name"],
                    "rol": actor["primary_role"],
                })

    for doc in docs:
        doc_tags = set()
        doc_actor_ids = set()
        for c in doc["chunks"]:
            c["actors"] = actors_per_chunk.get(c["chunk_id"], [])
            doc_tags.update(c["thematic_tags"])
            for a in c["actors"]:
                doc_actor_ids.add(a["actor_id"])
        doc["thematic_tags"] = sorted(doc_tags)
        doc["actor_count"] = len(doc_actor_ids)

    places_geojson = build_places_geojson(docs)

    # Validate 100% of actor mentions point to valid chunks & folios & verbatim quotes
    all_chunks = {c["chunk_id"]: c for d in docs for c in d["chunks"]}
    for actor in actors:
        for m in actor["mentions"]:
            assert m["chunk_id"] in all_chunks, f"Invalid chunk_id {m['chunk_id']}"
            assert m["folio"] == all_chunks[m["chunk_id"]]["folio_label"]
            assert m["cita_textual"] in all_chunks[m["chunk_id"]]["verbatim_text"], (
                f"Quote not verbatim in {m['chunk_id']}: {m['cita_textual']}"
            )

    corpus_out = {
        "thematic_tags": THEMATIC_TAGS,
        "documents": docs,
    }
    (PUBLIC_DATA_DIR / "corpus.json").write_text(
        json.dumps(corpus_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (PUBLIC_DATA_DIR / "actors.json").write_text(
        json.dumps({"actors": actors}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (PUBLIC_DATA_DIR / "places.geojson").write_text(
        json.dumps(places_geojson, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"[02_extract_entities] Verified {len(actors)} canonical actors, "
        f"{len(verified_mentions)} verbatim-checked mentions, "
        f"{len(places_geojson['features'])} places."
    )


if __name__ == "__main__":
    main()
