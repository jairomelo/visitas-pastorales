from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import re
from pathlib import Path
from typing import Any

from pipeline.config import (
    ATTRIBUTION_PATH,
    PUBLIC_DATA_DIR,
    SOURCES_DIR,
    call_chat_llm,
    normalize_match_key,
)

# Deterministic paleographic/colonial normalization rules (also fallback if LLM unavailable)
PALEOGRAPHIC_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\[([^\[\]]+)\]", r"\1"),  # expand [us], [ño], [ilustrisimo] -> us, ño, ilustrisimo
    (r"\bSn\.", "San"),
    (r"\bS\.?\s*M\.?\s*C\.?\s*(?:J\.|Va\.?|)?", "Su Majestad Católica"),
    (r"\bS\.?\s*S\.?\s*Y\.?", "Su Señoría Ilustrísima"),
    (r"\bS\.?\s*Il(?:ustrisi)?ma\b", "Su Ilustrísima"),
    (r"\bV\.?\s*S\.?\b", "Vuestra Señoría"),
    (r"\bFr\.?\s*", "Fray "),
    (r"\bD\.?\s*n\b", "Don"),
    (r"\bDn\.", "Don"),
    (r"\bYglesia\b", "Iglesia"),
    (r"\byndios\b", "indios"),
    (r"\byndio\b", "indio"),
    (r"\bymagenes\b", "imágenes"),
    (r"\bcelbrado\b", "celebrado"),
    (r"\bmisarum solemnia\b", "missarum solemnia"),
    (r"\bxristiana\b", "cristiana"),
    (r"\bxprianas\b", "cristianas"),
    (r"\bcathesismo\b", "catecismo"),
    (r"\bfeligrecia\b", "feligresía"),
    (r"\bobenciones\b", "obvenciones"),
    (r"\bdho\b", "dicho"),
    (r"\bdha\b", "dicha"),
    (r"\bq\.", "que"),
    (r"\bpra\b", "para"),
    (r"\bassi\b", "así"),
    (r"\bovispo\b", "obispo"),
    (r"\bobpo\b", "obispo"),
]


def clean_html_keep_text(text: str) -> str:
    # Convert <sup>1</sup> to [1] before stripping remaining HTML tags
    text = re.sub(r"<sup>([^<]+)</sup>", r"[\1]", text)
    text = re.sub(r"<[^>]+>", "", text)
    # Remove markdown link wrapper around footnote [1](#_bookmark0) -> [1]
    text = re.sub(r"\[(\d+)\]\(#[^)]+\)", r"[\1]", text)
    # Unescape markdown backslash-escaped punctuation (1780\., f\., 10\.)
    text = text.replace("\\.", ".")
    # Clean blockquote prefixes and bold/italic markers for plain text fidelity
    lines = []
    for line in text.splitlines():
        line = re.sub(r"^\s*>\s?", "", line)
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r"\*{1,2}([^*\n]+)\*{1,2}", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def deterministic_normalize(verbatim: str, transcription_type: str) -> str:
    text = verbatim
    if transcription_type == "paleografica":
        # Join line-break slashes: "a / baptisterio" or "en / tre" -> handle word splits
        text = re.sub(r"\s*/\s*\n\s*", " ", text)
        text = re.sub(r"\s+/\s+", " ", text)
        # Rejoin broken hyphenless words caused by line breaks in Guaxolotitlan
        broken_words = {
            "Il ustrisimo": "Ilustrísimo",
            "Il us t risi mo": "Ilustrísimo",
            "Ilustrisi mo": "Ilustrísimo",
            "Seño r": "Señor",
            "Havien do": "Habiendo",
            "personalm en te": "personalmente",
            "cu rato": "curato",
            "mejo r": "mejor",
            "or de n": "orden",
            "go vierno": "gobierno",
            "feligre ses": "feligreses",
            "suce sores": "sucesores",
            "provi dencias": "providencias",
            "sig uien tes": "siguientes",
            "Primeram en te": "Primeramente",
            "ba ptisterio": "baptisterio",
            "buenam en te": "buenamente",
            "pu erta": "puerta",
            "sa grario": "sagrario",
            "sacrista nes": "sacristanes",
            "va rias": "varias",
            "de ligencia": "diligencia",
            "domin gos": "domingos",
            "Qu aresma": "Cuaresma",
            "evan g eli o": "evangelio",
            "conven ien tes": "convenientes",
            "competen te": "competente",
            "especialm en te": "especialmente",
            "ca thesismo": "catecismo",
            "solam en te": "solamente",
            "sacram en tos": "sacramentos",
            "en tierro": "entierro",
            "pre cepto": "precepto",
            "for mla": "formal",
            "habe res": "haberes",
            "per muta": "permuta",
            "convalecidos": "convalecidos",
            "en bien": "envíen",
            "en tre": "entre",
            "R everendo": "Reverendo",
            "xpria nas": "cristianas",
            "obserban cia": "observancia",
            "co mo": "como",
            "chris tiana": "cristiana",
            "omi sos": "omisos",
            "obedi entes": "obedientes",
            "puntualm en te": "puntualmente",
            "concienci as": "conciencias",
            "pro sedera": "procederá",
            "pu eblos": "pueblos",
            "cab ecer a": "cabecera",
            "then ien te": "teniente",
            "pre sencia": "presencia",
            "antece de": "antecede",
            "Hu izo": "Huitzo",
            "Guaxoloti tlan": "Guaxolotitlán",
            "cav ecer a": "cabecera",
            "es ta": "está",
        }
        # Expand [..] first
        text = re.sub(r"\[([^\[\]]+)\]", r"\1", text)
        for bad, good in broken_words.items():
            text = re.sub(re.escape(bad), good, text, flags=re.IGNORECASE)
    for pattern, repl in PALEOGRAPHIC_REPLACEMENTS:
        text = re.sub(pattern, repl, text)
    # Remove inline folio tags like (F. 618), f. 623v, (F. 619 v.) for smoother reading
    text = re.sub(r"\(\s*[Ff]\.?\s*\d+\s*[rvRV]?\.?\s*\)", "", text)
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def llm_normalize_chunk(verbatim: str, curato: str, transcription_type: str, chunk_id: str) -> str:
    det = deterministic_normalize(verbatim, transcription_type)
    if transcription_type != "paleografica":
        return det

    system_prompt = (
        "Eres un especialista en paleografía y edición modernizada de documentos novohispanos del siglo XVIII (Oaxaca). "
        "Tu tarea es producir una lectura normalizada en español moderno SIN alterar el contenido, los nombres propios, "
        "las cifras ni el sentido jurídico-eclesiástico del texto original. "
        "Reglas: (1) Une palabras partidas por cortes de línea '/' y resuelve abreviaturas coloniales ([ño] -> año, Ilmo. -> Ilustrísimo, "
        "Fr. -> Fray, q. -> que, dha. -> dicha); (2) Corrige ortografía arcaica (yglesia -> iglesia, assi -> así, xristiana -> cristiana, "
        "hazer -> hacer, mugeres -> mujeres) y añade puntuación y tildes modernas; (3) Conserva íntegramente los nombres propios de personas "
        "y lugares tal como están (p. ej. Guaxolotitlán, Ortigosa, Megía/Mejía); (4) No resumas, no omitas cláusulas y no agregues explicaciones. "
        "Devuelve únicamente el texto normalizado."
    )
    user_prompt = f"Curato: {curato}\nTexto original:\n{verbatim}"
    try:
        out = call_chat_llm(
            role="llm",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.05,
            max_tokens=3000,
            cache_key=f"norm_{chunk_id}",
        ).strip()
        # Sanity check: normalized output shouldn't collapse or explode wildly
        if len(out) < len(det) * 0.55 or len(out) > len(det) * 1.8:
            return det
        return out
    except Exception:
        return det


def resolve_attribution(filename: str) -> dict[str, Any]:
    entries = json.loads(ATTRIBUTION_PATH.read_text(encoding="utf-8"))
    fname_norm = normalize_match_key(filename)

    # 1. Explicit match in contributions[]
    for entry in entries:
        for contrib in entry.get("contributions") or []:
            if normalize_match_key(str(contrib)) == fname_norm or str(contrib) == filename:
                return {
                    "researcher": entry["researcher"],
                    "attribution_source": "attribution.json",
                    "attributed": True,
                }

    # 2. Fallback match by researcher surname/first name in filename
    for entry in entries:
        researcher = entry["researcher"]
        tokens = [t for t in normalize_match_key(researcher).split() if len(t) >= 4]
        if any(tok in fname_norm for tok in tokens):
            return {
                "researcher": researcher,
                "attribution_source": "filename_fallback",
                "attributed": True,
            }

    # 3. Neutral fallback
    return {
        "researcher": "Transcripción pendiente de atribución",
        "attribution_source": "pending",
        "attributed": False,
    }


def make_chunk(
    doc_id: str,
    idx: int,
    section_title: str,
    section_type: str,
    folio_start: str | None,
    folio_end: str | None,
    raw_text: str,
    curato: str,
    transcription_type: str,
    editorial_notes: list[str] | None = None,
) -> dict[str, Any]:
    chunk_id = f"{doc_id}-c{idx:02d}"
    verbatim = clean_html_keep_text(raw_text)
    normalized = deterministic_normalize(verbatim, transcription_type)
    folio_label = (
        folio_start
        if folio_start == folio_end
        else (f"{folio_start}–{folio_end}" if folio_start and folio_end else (folio_start or "s/f"))
    )
    return {
        "chunk_id": chunk_id,
        "doc_id": doc_id,
        "order": idx,
        "section_title": section_title,
        "section_type": section_type,  # encabezado | providencia | capitulo | anexo | certificacion
        "folio_start": folio_start or "s/f",
        "folio_end": folio_end or folio_start or "s/f",
        "folio_label": folio_label,
        "verbatim_text": verbatim,
        "normalized_text": normalized,
        "editorial_notes": editorial_notes or [],
        "thematic_tags": [],
        "actors": [],
        "places": [],
    }


def parse_guaxolotitlan(path: Path) -> dict[str, Any]:
    doc_id = "guaxolotitlan-1780"
    lines = path.read_text(encoding="utf-8").splitlines()
    # Track folio markers on standalone lines: 227r, 277v, 278r, 278v
    folio_re = re.compile(r"^(227r|277v|278r|278v)\s*$")
    cur_folio = "227r"
    blocks: list[tuple[str, str, str, str, str]] = []  # (title, stype, f_start, f_end, text)

    buf: list[str] = []
    f_start = "227r"
    f_end = "227r"
    title = "Encabezado y proemio"
    stype = "encabezado"

    def flush():
        nonlocal buf
        txt = "\n\n".join([b for b in buf if b.strip()]).strip()
        if txt:
            blocks.append((title, stype, f_start, f_end, txt))
        buf = []

    for line in lines:
        s = line.strip()
        if not s:
            continue
        m_fol = folio_re.match(s)
        if m_fol:
            cur_folio = m_fol.group(1)
            f_end = cur_folio
            continue

        m_prov = re.match(r"^([1-6]a)\.\s+", s)
        if m_prov:
            flush()
            num = m_prov.group(1)
            title = f"Providencia {num}"
            stype = "providencia"
            f_start = cur_folio
            f_end = cur_folio
            buf.append(s)
            continue

        if s.startswith("En onze dias de"):
            flush()
            title = "Diligencia de publicación y certificación (1780–1783)"
            stype = "certificacion"
            f_start = cur_folio
            f_end = cur_folio
            buf.append(s)
            continue

        if not buf:
            f_start = cur_folio
        f_end = cur_folio
        buf.append(s)

    flush()
    attr = resolve_attribution(path.name)
    chunks = [
        make_chunk(doc_id, i + 1, t, st, fs, fe, txt, "San Pablo Guaxolotitlán", "paleografica")
        for i, (t, st, fs, fe, txt) in enumerate(blocks)
    ]
    return {
        "doc_id": doc_id,
        "slug": doc_id,
        "title": "Auto de visita de San Pablo Guaxolotitlán (Huitzo), 1780",
        "curato": "Guaxolotitlán",
        "curato_display": "San Pablo Guaxolotitlán (Huitzo)",
        "doc_type": "auto_visita",
        "date": "1780-06-09",
        "date_display": "9 de junio de 1780",
        "year": 1780,
        "itinerary_order": 5,
        "transcription_type": "paleografica",
        "archive_ref": "AGI, México, 2588, N. 2. 29, ff. 227r, 277v–278v",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": [
            "La foliación del manuscrito salta de 227r a 277v–278v en la transcripción original; se preserva fielmente la foliación consignada."
        ],
        "chunks": chunks,
    }


def extract_inline_folios(text: str) -> list[str]:
    found = []
    for m in re.finditer(r"(?:\(\s*)?[Ff]\.?\s*(\d+)\s*([rvRV])?\.?(?:\s*\))?", text):
        num = m.group(1)
        side = (m.group(2) or "").lower()
        # Normalize known typo F. 6161 -> 616r and F.671v -> 617v in Nexapa while keeping raw text intact
        if num == "6161":
            label = "616r"
        elif num == "671" and side == "v":
            label = "617v"
        else:
            label = f"{num}{side}" if side else f"{num}r"
        found.append(label)
    return found


def parse_nexapa(path: Path) -> dict[str, Any]:
    doc_id = "nexapa-1781"
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    blocks: list[tuple[str, str, str, str, str]] = []
    cur_folio = "616r"

    def folio_span(txt: str, start_f: str) -> tuple[str, str, str]:
        fols = extract_inline_folios(txt)
        if not fols:
            return start_f, start_f, start_f
        return start_f if txt.lstrip().startswith("La ") else fols[0], fols[-1], fols[-1]

    proemio_lines = []
    prov_lines: list[tuple[str, str, str]] = []
    for line in lines:
        if line.startswith("La primera:"):
            prov_lines.append(("Providencia 1", "providencia", line))
        elif line.startswith("La segunda:"):
            prov_lines.append(("Providencia 2", "providencia", line))
        elif line.startswith("La tercera:"):
            prov_lines.append(("Providencia 3", "providencia", line))
        elif line.startswith("La cuarta:"):
            prov_lines.append(("Providencia 4", "providencia", line))
        elif line.startswith("La quinta:"):
            prov_lines.append(("Providencia 5", "providencia", line))
        elif line.startswith("Finalmente,"):
            prov_lines.append(("Cláusula final y publicación", "providencia", line))
        elif line.startswith("Concuerda con las providencias"):
            prov_lines.append(("Certificación (10 de septiembre de 1783)", "certificacion", line))
        else:
            proemio_lines.append(line)

    proemio_txt = "\n\n".join(proemio_lines)
    fs, fe, cur_folio = folio_span(proemio_txt, cur_folio)
    blocks.append(("Encabezado y proemio", "encabezado", fs, fe, proemio_txt))
    for t, st, txt in prov_lines:
        fols = extract_inline_folios(txt)
        fs = cur_folio
        fe = fols[-1] if fols else cur_folio
        cur_folio = fe
        blocks.append((t, st, fs, fe, txt))

    attr = resolve_attribution(path.name)
    chunks = [
        make_chunk(doc_id, i + 1, t, st, fs, fe, txt, "Santo Domingo Nexapa", "modernizada")
        for i, (t, st, fs, fe, txt) in enumerate(blocks)
    ]
    return {
        "doc_id": doc_id,
        "slug": doc_id,
        "title": "Auto de visita de Santo Domingo Nexapa (en San Bartolomé Yautepec), 1781",
        "curato": "Nexapa",
        "curato_display": "Santo Domingo Nexapa / San Bartolomé Yautepec",
        "doc_type": "auto_visita",
        "date": "1781-12-17",
        "date_display": "17 de diciembre de 1781",
        "year": 1781,
        "itinerary_order": 6,
        "transcription_type": "modernizada",
        "archive_ref": "AGI, México, 2588, N. 4. 88, ff. 616r–621r",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": [
            "En la transcripción original aparecen las variantes 'F. 6161' (f. 616r) y 'F.671v.' (f. 617v) por secuencia de foliación."
        ],
        "chunks": chunks,
    }


def parse_acayucan(path: Path) -> dict[str, Any]:
    doc_id = "acayucan-1779"
    lines = path.read_text(encoding="utf-8").splitlines()
    # Extract editorial notes separately
    doc_notes: list[str] = [
        "Documento en formato de resumen anotado conservado sin foliación en AGI, México, 2588."
    ]
    clean_lines: list[str] = []
    fn_note = ""
    for line in lines:
        s = line.strip()
        if s.startswith("> <span id=\"_bookmark0\"") or "<sup>1</sup> Esta determinación llama la atención" in s:
            fn_note = clean_html_keep_text(s)
            doc_notes.append(f"Nota editorial sobre Soteapan y Mecayapan: {fn_note}")
            continue
        if "LA RELACIÓN DE LAS COFRADÍAS DEL CURATO DE ACAYUCAN" in s:
            doc_notes.append(clean_html_keep_text(s))
            continue
        clean_lines.append(line)

    # Group into logical chunks
    blocks: list[tuple[str, str, str, list[str]]] = []  # (title, stype, text, chunk_notes)
    buf: list[str] = []
    title = "Encabezado y proemio (Resumen)"
    stype = "encabezado"
    chunk_notes: list[str] = []

    def flush():
        nonlocal buf, chunk_notes
        txt = "\n\n".join([b for b in buf if b.strip()]).strip()
        if txt:
            blocks.append((title, stype, txt, chunk_notes))
        buf = []
        chunk_notes = []

    for line in clean_lines:
        s = line.strip()
        if not s or s == "#":
            continue
        m_num = re.match(r"^(\d+)\.\s+(.*)", s)
        if m_num and stype != "anexo":
            flush()
            n = int(m_num.group(1))
            title = f"Providencia {n}"
            stype = "providencia"
            buf.append(s)
            if n == 2 and fn_note:
                chunk_notes.append(fn_note)
            continue
        if s.startswith("# Que todas las cofradías"):
            flush()
            title = "Providencia 10 (Cofradías, hermandades y ganado)"
            stype = "providencia"
            buf.append("10. " + s.lstrip("# ").strip())
            continue
        if s.startswith("Encarga su ilustrísima al cura"):
            flush()
            title = "Exhortación y agregado sobre velorios (14 de febrero de 1779)"
            stype = "providencia"
            buf.append(s)
            continue
        if "Auto de entablación de algunas festividades" in s:
            flush()
            title = "Auto de entablación de festividades y misas (15 de febrero de 1779)"
            stype = "anexo"
            buf.append(s)
            continue
        if s == "> III":
            flush()
            title = "Providencias sobre libros parroquiales de bautismos"
            stype = "anexo"
            buf.append(s)
            continue
        buf.append(s)

    flush()
    attr = resolve_attribution(path.name)
    chunks = [
        make_chunk(doc_id, i + 1, t, st, "s/f", "s/f", txt, "San Martín Acayucan", "resumen_anotado", cnotes)
        for i, (t, st, txt, cnotes) in enumerate(blocks)
    ]
    return {
        "doc_id": doc_id,
        "slug": doc_id,
        "title": "Providencias de visita de San Martín Acayucan, 1779",
        "curato": "Acayucan",
        "curato_display": "San Martín Acayucan",
        "doc_type": "auto_visita",
        "date": "1779-02-13",
        "date_display": "13–15 de febrero de 1779",
        "year": 1779,
        "itinerary_order": 3,
        "transcription_type": "resumen_anotado",
        "archive_ref": "AGI, México, 2588, sin foliación",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": doc_notes,
        "chunks": chunks,
    }


def parse_chinameca(path: Path) -> dict[str, Any]:
    doc_id = "chinameca-1779"
    lines = path.read_text(encoding="utf-8").splitlines()
    doc_notes: list[str] = []
    clean_lines: list[str] = []
    for line in lines:
        s = line.strip()
        if s.startswith("> *Nota:"):
            doc_notes.append(clean_html_keep_text(s))
            continue
        clean_lines.append(line)

    blocks: list[tuple[str, str, str, list[str]]] = []
    buf: list[str] = []
    title = "Encabezado y nómina de pueblos del curato"
    stype = "encabezado"
    cnotes: list[str] = []

    def flush():
        nonlocal buf, cnotes
        txt = "\n\n".join([b for b in buf if b.strip()]).strip()
        if txt:
            blocks.append((title, stype, txt, cnotes))
        buf = []
        cnotes = []

    for line in clean_lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("**Cofradía del Santísimo Sacramento de Chinameca**"):
            flush()
            title = "Cofradía del Santísimo Sacramento de Chinameca"
            stype = "providencia"
            cnotes = list(doc_notes)
            buf.append(s)
        elif s.startswith("# Cofradía de nuestra Señora de la Candelaria, en Xaltipam"):
            flush()
            title = "Cofradías de Xaltipam y Otiapam"
            stype = "providencia"
            buf.append(s)
        elif s.startswith("# Cofradía de nuestra Señora de la Natividad de Cosoliacaque"):
            flush()
            title = "Cofradía de Ntra. Sra. de la Natividad de Cosoliacaque"
            stype = "providencia"
            buf.append(s)
        elif s.startswith("# Hermandad de la Purísima Concepción"):
            flush()
            title = "Hermandad de la Purísima Concepción (Cosoliacaque)"
            stype = "providencia"
            buf.append(s)
        elif s.startswith("San Francisco Minzapan"):
            flush()
            title = "Hermandades y cofradías de San Francisco Minzapan"
            stype = "providencia"
            buf.append(s)
        elif s.startswith("# Cofradía de Nuestra Señora de la Concepción, llamada La gachupina"):
            flush()
            title = "Cofradía de Ntra. Sra. de la Concepción (La Gachupina), Chinameca"
            stype = "providencia"
            buf.append(s)
        else:
            buf.append(s)

    flush()
    attr = resolve_attribution(path.name)
    chunks = [
        make_chunk(doc_id, i + 1, t, st, "s/f", "s/f", txt, "Chinameca", "resumen_anotado", cn)
        for i, (t, st, txt, cn) in enumerate(blocks)
    ]
    return {
        "doc_id": doc_id,
        "slug": doc_id,
        "title": "Testimonio de Santa Visita del curato de Chinameca y pueblos sujetos, 1779",
        "curato": "Chinameca",
        "curato_display": "Chinameca y pueblos sujetos",
        "doc_type": "auto_visita",
        "date": "1779-02-20",
        "date_display": "Año de 1779",
        "year": 1779,
        "itinerary_order": 4,
        "transcription_type": "resumen_anotado",
        "archive_ref": "AGI, México, 2588, Año de 1779 (30 fojas)",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": doc_notes,
        "chunks": chunks,
    }


def parse_selene_split(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    marker = "**San Juan Bautista Yalalag**"
    idx = text.find(marker)
    assert idx != -1, "Split marker for Yalalag not found"
    part_tlaco = text[:idx].strip().splitlines()
    part_yalalag = text[idx:].strip().splitlines()
    attr = resolve_attribution(path.name)

    def build_chunks(doc_id: str, lines: list[str], curato_name: str) -> list[dict[str, Any]]:
        blocks: list[tuple[str, str, str]] = []
        buf: list[str] = []
        title = "Encabezado y proemio"
        stype = "encabezado"

        def flush():
            nonlocal buf
            txt = "\n\n".join([b for b in buf if b.strip()]).strip()
            if txt:
                blocks.append((title, stype, txt))
            buf = []

        for line in lines:
            s = line.strip()
            if not s:
                continue
            m_num = re.match(r"^(\d+)(?:\\\.|[\.,]-?|\.-)\s*(.*)", s)
            if m_num:
                flush()
                title = f"Providencia {m_num.group(1)}"
                stype = "providencia"
                buf.append(s)
            elif s.startswith("Y exhortando su señoría") or s.startswith("Y encargando como su señoría"):
                flush()
                title = "Exhortación final y publicación"
                stype = "providencia"
                buf.append(s)
            elif s.startswith("Otro sí, mediante"):
                flush()
                title = "Otrosí sobre cuentas de cofradías y ornamentos"
                stype = "anexo"
                buf.append(s)
            elif s.startswith("La cual copia con cuerda") or s.startswith("Yo el infrascrito cura"):
                flush()
                title = "Certificación de copia (1783)"
                stype = "certificacion"
                buf.append(s)
            else:
                buf.append(s)
        flush()
        return [
            make_chunk(doc_id, i + 1, t, st, "s/f", "s/f", txt, curato_name, "paleografica")
            for i, (t, st, txt) in enumerate(blocks)
        ]

    doc_tlaco = {
        "doc_id": "tlacochahuaya-1778",
        "slug": "tlacochahuaya-1778",
        "title": "Auto de visita de San Jerónimo Tlacochahuaya, 1778",
        "curato": "Tlacochahuaya",
        "curato_display": "San Jerónimo Tlacochahuaya",
        "doc_type": "auto_visita",
        "date": "1778-11-14",
        "date_display": "14 de noviembre de 1778",
        "year": 1778,
        "itinerary_order": 1,
        "transcription_type": "paleografica",
        "archive_ref": "AGI, México, 2588, Auto de visita de San Jerónimo Tlacochahuaya (1778)",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": [],
        "chunks": build_chunks("tlacochahuaya-1778", part_tlaco, "San Jerónimo Tlacochahuaya"),
    }
    doc_yalalag = {
        "doc_id": "yalalag-1778",
        "slug": "yalalag-1778",
        "title": "Auto de visita de San Juan Bautista Yalalag, 1778",
        "curato": "Yalalag",
        "curato_display": "San Juan Bautista Yalalag",
        "doc_type": "auto_visita",
        "date": "1778-12-10",
        "date_display": "10 de diciembre de 1778",
        "year": 1778,
        "itinerary_order": 2,
        "transcription_type": "paleografica",
        "archive_ref": "AGI, México, 2588, Auto de visita de San Juan Bautista Yalalag (1778)",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": [],
        "chunks": build_chunks("yalalag-1778", part_yalalag, "San Juan Bautista Yalalag"),
    }
    return [doc_tlaco, doc_yalalag]


def parse_laura_split(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    marker = "1781-26"
    idx = text.find(marker)
    assert idx != -1, "Split marker for Huamelula not found"
    part_teq = text[:idx].strip().splitlines()
    part_hua = text[idx:].strip().splitlines()
    attr = resolve_attribution(path.name)

    folio_line_re = re.compile(
        r"^(?:f\\?\.?\s*)?(\d{3})(?:[-\s]*(vuelta|v))?(?:\s*\[[^\]]+\])?\s*$",
        re.IGNORECASE,
    )

    def parse_sectioned(
        doc_id: str,
        lines: list[str],
        curato_name: str,
        init_folio: str,
        ordinals: list[tuple[re.Pattern[str], str, str]],
    ) -> list[dict[str, Any]]:
        cur_folio = init_folio
        blocks: list[tuple[str, str, str, str, str]] = []
        buf: list[str] = []
        title = "Encabezado y proemio"
        stype = "encabezado"
        f_start = init_folio
        f_end = init_folio

        def flush():
            nonlocal buf
            txt = "\n\n".join([b for b in buf if b.strip()]).strip()
            if txt:
                blocks.append((title, stype, f_start, f_end, txt))
            buf = []

        for line in lines:
            s = line.strip()
            if not s:
                continue
            mf = folio_line_re.match(s)
            if mf:
                num = mf.group(1)
                side = "v" if mf.group(2) else "r"
                cur_folio = f"{num}{side}"
                f_end = cur_folio
                continue

            matched = False
            for pat, new_title, new_stype in ordinals:
                if pat.match(s):
                    flush()
                    title = new_title
                    stype = new_stype
                    f_start = cur_folio
                    f_end = cur_folio
                    buf.append(s)
                    matched = True
                    break
            if matched:
                continue

            if not buf:
                f_start = cur_folio
            f_end = cur_folio
            buf.append(s)
        flush()
        return [
            make_chunk(doc_id, i + 1, t, st, fs, fe, txt, curato_name, "modernizada")
            for i, (t, st, fs, fe, txt) in enumerate(blocks)
        ]

    teq_ordinals = [
        (re.compile(r"^La primera\b"), "Providencia 1 (Iglesia, cálices, llaves e imágenes)", "providencia"),
        (re.compile(r"^Segunda\.\s+La segunda\b"), "Providencia 2 (Residencia y vicario)", "providencia"),
        (re.compile(r"^Tercera\.\s+La tercera\b"), "Providencia 3 (Misas, doctrina y escuelas)", "providencia"),
        (re.compile(r"^Cuarta,\s+la cuarta\b"), "Providencia 4 (Sacramentos, arancel y servicios)", "providencia"),
        (re.compile(r"^Quinta\.\s+La quinta\b"), "Providencia 5 (Cofradías, haciendas y hermandades)", "providencia"),
        (re.compile(r"^Sexta\s+La sexta\b"), "Providencia 6 (Hermandades de Zapotitlán)", "providencia"),
        (re.compile(r"^7ª\.\s+La séptima\b"), "Providencia 7 (Libros de cofradías y exención de alcabala)", "providencia"),
        (re.compile(r"^8ª\.\s+La octava\b"), "Providencia 8 (Facultades de absolución)", "providencia"),
        (re.compile(r"^9ª\.\s+La novena\b"), "Providencia 9 (Libro de cordilleras y publicación)", "providencia"),
        (re.compile(r"^En veinte y tres de dicho mes"), "Diligencia de publicación y certificación (1781–1783)", "certificacion"),
    ]
    hua_ordinals = [
        (re.compile(r"^El primero:"), "Providencia 1 (Ornamentos, vasos sagrados, retablo y llaves)", "providencia"),
        (re.compile(r"^El segundo:"), "Providencia 2 (Residencia, vicario, doctrina y entierros)", "providencia"),
        (re.compile(r"^Tercero\.\s+El tercero:"), "Providencia 3 (Escuelas y depósito de mujeres)", "providencia"),
        (re.compile(r"^Cuarto\.\s+El cuarto:"), "Providencia 4 (Matrimonios, servicio del novio y gastos)", "providencia"),
        (re.compile(r"^Quinto\s+el quinto"), "Providencia 5 (Cofradía del Rosario y Santo Cristo de Astata)", "providencia"),
        (re.compile(r"^Sexto\.\s+El sexto"), "Providencia 6 (Exención de alcabala)", "providencia"),
        (re.compile(r"^Séptimo\s+el séptimo:"), "Providencia 7 (Inventario de bienes eclesiásticos)", "providencia"),
        (re.compile(r"^Octavo\.\s+El octavo"), "Providencia 8 (Facultades de absolución)", "providencia"),
        (re.compile(r"^Finalmente,\s+su señoría"), "Exhortación final, soldados y libro de cordilleras", "providencia"),
        (re.compile(r"^En 27 de dicho mes"), "Diligencia de publicación y certificación (1781–1783)", "certificacion"),
    ]

    doc_teq = {
        "doc_id": "tequisistlan-1781",
        "slug": "tequisistlan-1781",
        "title": "Auto de visita de Tequisistlán (en Tlacolula), 1781",
        "curato": "Tequisitlán",
        "curato_display": "Tequisistlán / Santa María Asunción Tlacolula",
        "doc_type": "auto_visita",
        "date": "1781-12-22",
        "date_display": "22 de diciembre de 1781",
        "year": 1781,
        "itinerary_order": 7,
        "transcription_type": "modernizada",
        "archive_ref": "AGI, México, 2588, ff. 623r–631v",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": [],
        "chunks": parse_sectioned("tequisistlan-1781", part_teq, "Tequisistlán", "623r", teq_ordinals),
    }
    doc_hua = {
        "doc_id": "huamelula-1781",
        "slug": "huamelula-1781",
        "title": "Auto de visita de San Pedro Huamelula, 1781",
        "curato": "Huamelula",
        "curato_display": "San Pedro Huamelula",
        "doc_type": "auto_visita",
        "date": "1781-12-26",
        "date_display": "26 de diciembre de 1781",
        "year": 1781,
        "itinerary_order": 8,
        "transcription_type": "modernizada",
        "archive_ref": "AGI, México, 2588, N. 4.90, ff. 632r–639r",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": [],
        "chunks": parse_sectioned("huamelula-1781", part_hua, "San Pedro Huamelula", "632r", hua_ordinals),
    }
    return [doc_teq, doc_hua]


def parse_tabaa(path: Path) -> dict[str, Any]:
    doc_id = "tabaa-1784"
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    blocks: list[tuple[str, str, str, str, str]] = []
    buf: list[str] = []
    title = "Encabezado, exordio y causas de las costumbres"
    stype = "encabezado"
    cur_folio = "879r"
    f_start = "879r"
    f_end = "879r"

    def flush():
        nonlocal buf
        txt = "\n\n".join([b for b in buf if b.strip()]).strip()
        if txt:
            blocks.append((title, stype, f_start, f_end, txt))
        buf = []

    chap_pats = [
        (re.compile(r"^En cuanto a que en el primero\b"), "Capítulo 1 (Delitos y faltas que motivan los azotes)"),
        (re.compile(r"^En cuanto al segundo:"), "Capítulo 2 (Número de azotes y ejecutores)"),
        (re.compile(r"^En cuanto al tercero\b"), "Capítulo 3 (Ausencia de infamia y oficios honoríficos)"),
        (re.compile(r"^En cuanto al cuarto\b"), "Capítulo 4 (Utilidades espirituales y temporales frente al alcalde mayor)"),
        (re.compile(r"^En cuanto al quinto\b"), "Capítulo 5 (Medios para la asistencia a doctrina y escuela)"),
        (re.compile(r"^Y porque en el modo\b"), "Cláusula final y firma (15 de enero de 1784)"),
    ]

    for line in lines:
        fols = extract_inline_folios(line)
        matched = False
        for pat, new_title in chap_pats:
            if pat.match(line):
                flush()
                title = new_title
                stype = "capitulo" if "Capítulo" in new_title else "certificacion"
                f_start = cur_folio
                f_end = fols[-1] if fols else cur_folio
                if fols:
                    cur_folio = fols[-1]
                buf.append(line)
                matched = True
                break
        if matched:
            continue
        if not buf:
            f_start = cur_folio
        if fols:
            cur_folio = fols[-1]
            f_end = cur_folio
        else:
            f_end = cur_folio
        buf.append(line)
    flush()

    attr = resolve_attribution(path.name)
    chunks = [
        make_chunk(doc_id, i + 1, t, st, fs, fe, txt, "San Juan Tabaá", "modernizada")
        for i, (t, st, fs, fe, txt) in enumerate(blocks)
    ]
    return {
        "doc_id": doc_id,
        "slug": doc_id,
        "title": "Informe sobre el castigo de azotes en San Juan Tabaá, 1784",
        "curato": "Tabaa",
        "curato_display": "San Juan Tabaá",
        "doc_type": "informe",
        "date": "1784-01-15",
        "date_display": "15 de enero de 1784",
        "year": 1784,
        "itinerary_order": 9,
        "transcription_type": "modernizada",
        "archive_ref": "AGI, México, 2588, N. 20, ff. 879r–881r",
        "source_file": path.name,
        "license": "CC BY-NC 4.0",
        **attr,
        "editorial_notes": [],
        "chunks": chunks,
    }


def parse_all_documents() -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    docs.extend(parse_selene_split(SOURCES_DIR / "Visita_Pastoral_Ortigoza, Selene García.md"))
    docs.append(parse_acayucan(SOURCES_DIR / "AGI, México, 2588, Visita del obispo a Acayucan.md"))
    docs.append(parse_chinameca(SOURCES_DIR / "AGI, México, 2588 Obispo Chinameca 1779.md"))
    docs.append(parse_guaxolotitlan(SOURCES_DIR / "Leg. 2588. 29. Guaxolotitlán (F. 227) Marta Martín.md"))
    docs.append(parse_nexapa(SOURCES_DIR / "Visita curato Nexapa, 1781, Huemac.md"))
    docs.extend(parse_laura_split(SOURCES_DIR / "informes Tequisitlán y Huamelula, Laura Machuca.md"))
    docs.append(parse_tabaa(SOURCES_DIR / "informe sobre azotes cura de Tabaa, 1784.md"))

    docs.sort(key=lambda d: d["itinerary_order"])

    # Parallelize LLM normalization for paleographic chunks not already normalized in cache
    paleo_targets: list[tuple[dict[str, Any], str]] = []
    for doc in docs:
        if doc["transcription_type"] == "paleografica":
            for c in doc["chunks"]:
                paleo_targets.append((c, doc["curato_display"]))
    if paleo_targets:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [
                pool.submit(
                    llm_normalize_chunk,
                    c["verbatim_text"],
                    curato_disp,
                    "paleografica",
                    c["chunk_id"],
                )
                for c, curato_disp in paleo_targets
            ]
            for (c, _), fut in zip(paleo_targets, futs):
                c["normalized_text"] = fut.result()

    # Validation checks
    assert len(docs) == 9, f"Expected 9 docs, got {len(docs)}"
    total_chunks = 0
    for doc in docs:
        assert doc["chunks"], f"Doc {doc['doc_id']} has no chunks"
        for c in doc["chunks"]:
            assert c["verbatim_text"].strip(), f"Empty verbatim_text in {c['chunk_id']}"
            assert c["normalized_text"].strip(), f"Empty normalized_text in {c['chunk_id']}"
            assert c["folio_label"].strip(), f"Missing folio_label in {c['chunk_id']}"
            total_chunks += 1
    print(f"[01_parse_and_chunk] Parsed {len(docs)} documents, {total_chunks} chunks successfully.")
    return docs


def main() -> None:
    docs = parse_all_documents()
    PUBLIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_path = PUBLIC_DATA_DIR / "corpus.json"
    out_path.write_text(
        json.dumps({"documents": docs}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[01_parse_and_chunk] Wrote {out_path}")


if __name__ == "__main__":
    main()
