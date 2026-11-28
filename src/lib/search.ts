import MiniSearch from 'minisearch';
import { stripDiacritics } from './citations';
import type { CorpusChunk, CorpusData, CorpusDocument, VectorMeta } from './types';

export interface SearchFilters {
  curato?: string;
  docType?: string;
  thematicTag?: string;
  researcher?: string;
}

export interface SearchHit {
  chunk: CorpusChunk;
  doc: CorpusDocument;
  score: number;
  matchType: 'ambas' | 'exacta' | 'conceptual';
  matchedTerms: string[];
}

export interface SearchResponse {
  hits: SearchHit[];
  mode: 'hibrida' | 'lexica';
  expandedTerms: string[];
  semanticNote?: string;
}

const COLONIAL_SYNONYMS: Record<string, string[]> = {
  prestamo: ['reditos', 'fiado', 'deudores', 'censo', 'principal', 'deuda', 'dependencias'],
  prestado: ['reditos', 'fiado', 'deudores', 'censo', 'principal', 'deuda'],
  dinero: ['pesos', 'reales', 'arca', 'caudal', 'limosna', 'principales', 'fondos'],
  cofradia: ['cofradias', 'hermandad', 'hermandades', 'mayordomo', 'mayordomos'],
  cofradias: ['cofradia', 'hermandad', 'hermandades', 'mayordomo', 'mayordomos'],
  ganado: ['vacuno', 'caballar', 'caballos', 'mulas', 'chinchorros', 'hacienda', 'rodeo', 'hierro'],
  indio: ['indios', 'naturales', 'feligreses', 'hijos'],
  indios: ['naturales', 'feligreses', 'hijos', 'indio'],
  castigo: ['azotes', 'azote', 'castigar', 'correccion', 'excomunion', 'multa', 'picota'],
  azotes: ['castigo', 'castigar', 'delitos', 'picota', 'topil'],
  escuela: ['escuelas', 'maestro', 'castellanos', 'primeras', 'letras', 'ninos'],
  escuelas: ['escuela', 'maestro', 'castellanos', 'ninos', 'doctrina'],
  fiesta: ['festividades', 'gastos', 'profanos', 'polvora', 'comelitonas', 'refrescos', 'velorios'],
  fiestas: ['festividades', 'gastos', 'profanos', 'polvora', 'comelitonas', 'convite'],
  cura: ['parroco', 'vicario', 'ministro', 'coadjutor', 'beneficiado'],
  arancel: ['obvenciones', 'sinodales', 'derechos', 'estipendio', 'limosna', 'racion'],
  afrodescendientes: ['negros', 'mulatos', 'pardos', 'chinos'],
  negros: ['mulatos', 'pardos', 'chinos', 'afrodescendientes'],
  tequisistlan: ['tequisitlan', 'tequiasistlan'],
  tequisitlan: ['tequisistlan', 'tequiasistlan'],
  huamelula: ['guamelula'],
  guamelula: ['huamelula'],
  guaxolotitlan: ['huitzo', 'huizo', 'guizo'],
  huitzo: ['guaxolotitlan', 'huizo', 'guizo'],
  ortigosa: ['ortigoza', 'ortigaza'],
  ortigoza: ['ortigosa', 'ortigaza'],
  mejia: ['megia', 'mexia'],
  megia: ['mejia', 'mexia'],
  enriquez: ['enriqyez'],
  corzo: ['corso'],
  arrazate: ['arrazate'],
};

interface IndexedRow {
  id: string;
  doc_id: string;
  curato: string;
  curato_display: string;
  doc_type: string;
  researcher: string;
  section_title: string;
  normalized_text: string;
  verbatim_text: string;
  thematic_tags_text: string;
  actors_text: string;
}

export class HybridSearchEngine {
  private corpus: CorpusData;
  private docMap = new Map<string, CorpusDocument>();
  private chunkMap = new Map<string, CorpusChunk>();
  private mini: MiniSearch<IndexedRow>;
  private vectors: Float32Array[] | null = null;
  private vectorMeta: VectorMeta | null = null;
  private vectorLoadPromise: Promise<void> | null = null;

  constructor(corpus: CorpusData) {
    this.corpus = corpus;
    const rows: IndexedRow[] = [];

    for (const doc of corpus.documents) {
      this.docMap.set(doc.doc_id, doc);
      for (const chunk of doc.chunks) {
        this.chunkMap.set(chunk.chunk_id, chunk);
        rows.push({
          id: chunk.chunk_id,
          doc_id: doc.doc_id,
          curato: doc.curato,
          curato_display: doc.curato_display,
          doc_type: doc.doc_type,
          researcher: doc.researcher,
          section_title: chunk.section_title,
          normalized_text: chunk.normalized_text,
          verbatim_text: chunk.verbatim_text,
          thematic_tags_text: chunk.thematic_tags
            .map((t) => `${t} ${corpus.thematic_tags[t] ?? ''}`)
            .join(' '),
          actors_text: chunk.actors.map((a) => `${a.canonical_name} ${a.rol}`).join(' '),
        });
      }
    }

    this.mini = new MiniSearch<IndexedRow>({
      fields: [
        'normalized_text',
        'verbatim_text',
        'section_title',
        'curato_display',
        'thematic_tags_text',
        'actors_text',
      ],
      storeFields: ['id', 'doc_id'],
      processTerm: (term) => stripDiacritics(term.toLowerCase()),
      searchOptions: {
        boost: {
          section_title: 2,
          curato_display: 2,
          actors_text: 1.8,
          thematic_tags_text: 1.5,
          normalized_text: 1.3,
          verbatim_text: 1.0,
        },
        fuzzy: 0.18,
        prefix: true,
      },
    });
    this.mini.addAll(rows);
  }

  async ensureVectorsLoaded(): Promise<boolean> {
    if (this.vectors && this.vectorMeta) return true;
    if (!this.vectorLoadPromise) {
      this.vectorLoadPromise = (async () => {
        try {
          const [metaResp, binResp] = await Promise.all([
            fetch('/data/vector-meta.json'),
            fetch('/data/vectors.bin'),
          ]);
          if (!metaResp.ok || !binResp.ok) return;
          const meta = (await metaResp.json()) as VectorMeta;
          if (meta.model !== '@cf/baai/bge-m3' || meta.dims !== 1024) return;
          const buf = await binResp.arrayBuffer();
          const int8 = new Int8Array(buf);
          if (int8.length !== meta.count * meta.dims) return;

          const decoded: Float32Array[] = new Array(meta.count);
          for (let i = 0; i < meta.count; i++) {
            const scale = meta.chunks[i].scale;
            const vec = new Float32Array(meta.dims);
            const offset = i * meta.dims;
            let normSq = 0;
            for (let d = 0; d < meta.dims; d++) {
              const v = int8[offset + d] * scale;
              vec[d] = v;
              normSq += v * v;
            }
            const norm = Math.sqrt(normSq) || 1;
            for (let d = 0; d < meta.dims; d++) {
              vec[d] /= norm;
            }
            decoded[i] = vec;
          }
          this.vectorMeta = meta;
          this.vectors = decoded;
        } catch {
          // Silent fallback to lexical search
        }
      })();
    }
    await this.vectorLoadPromise;
    return Boolean(this.vectors && this.vectorMeta);
  }

  private expandQueryTerms(query: string): {
    baseTerms: string[];
    expandedQuery: string;
    highlightTerms: string[];
  } {
    const rawTokens = stripDiacritics(query.toLowerCase())
      .split(/[^a-z0-9]+/)
      .filter((t) => t.length >= 2);
    const extras = new Set<string>();
    for (const tok of rawTokens) {
      const syns = COLONIAL_SYNONYMS[tok];
      if (syns) {
        for (const s of syns) extras.add(s);
      }
    }
    const all = Array.from(new Set([...rawTokens, ...extras]));
    return {
      baseTerms: rawTokens,
      expandedQuery: all.join(' '),
      highlightTerms: all,
    };
  }

  private matchesFilters(doc: CorpusDocument, chunk: CorpusChunk, filters: SearchFilters): boolean {
    if (filters.curato && doc.curato !== filters.curato) return false;
    if (filters.docType && doc.doc_type !== filters.docType) return false;
    if (filters.thematicTag && !chunk.thematic_tags.includes(filters.thematicTag)) return false;
    if (filters.researcher && doc.researcher !== filters.researcher) return false;
    return true;
  }

  private async fetchQueryEmbedding(query: string): Promise<number[] | null> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
      const resp = await fetch('/api/embed', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query }),
        signal: controller.signal,
      });
      if (!resp.ok) return null;
      const data = (await resp.json()) as { model?: string; dims?: number; vector?: number[] };
      if (
        data.model !== '@cf/baai/bge-m3' ||
        data.dims !== 1024 ||
        !Array.isArray(data.vector) ||
        data.vector.length !== 1024
      ) {
        return null;
      }
      return data.vector;
    } catch {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  async search(
    query: string,
    filters: SearchFilters = {},
    limit = 30
  ): Promise<SearchResponse> {
    const trimmed = query.trim();

    // Browse mode when query is empty: return filtered chunks in itinerary order
    if (!trimmed) {
      const hits: SearchHit[] = [];
      for (const doc of this.corpus.documents) {
        for (const chunk of doc.chunks) {
          if (this.matchesFilters(doc, chunk, filters)) {
            hits.push({
              chunk,
              doc,
              score: 1,
              matchType: 'exacta',
              matchedTerms: [],
            });
          }
        }
      }
      return {
        hits: hits.slice(0, limit),
        mode: 'lexica',
        expandedTerms: [],
      };
    }

    const { baseTerms, expandedQuery, highlightTerms } = this.expandQueryTerms(trimmed);

    // 1. Lexical search (base terms weighted higher + expanded colonial synonyms)
    const primaryLex = this.mini.search(trimmed, { combineWith: 'OR' });
    const synLex =
      expandedQuery !== trimmed
        ? this.mini.search(expandedQuery, { combineWith: 'OR' })
        : [];

    const lexRankMap = new Map<string, number>();
    const combinedLex = new Map<string, number>();
    primaryLex.forEach((res, idx) => {
      combinedLex.set(String(res.id), res.score * 1.4 + 1 / (idx + 1));
    });
    synLex.forEach((res) => {
      const prev = combinedLex.get(String(res.id)) ?? 0;
      combinedLex.set(String(res.id), prev + res.score * 0.65);
    });
    const sortedLexIds = Array.from(combinedLex.entries())
      .sort((a, b) => b[1] - a[1])
      .map(([id]) => id);
    sortedLexIds.forEach((id, rank) => lexRankMap.set(id, rank));

    // 2. Semantic search via /api/embed + int8 cosine similarity
    const semRankMap = new Map<string, number>();
    const semScoreMap = new Map<string, number>();
    let usedSemantic = false;

    const vectorsReady = await this.ensureVectorsLoaded();
    if (vectorsReady && this.vectors && this.vectorMeta) {
      const qVec = await this.fetchQueryEmbedding(trimmed);
      if (qVec) {
        usedSemantic = true;
        const scored: Array<{ id: string; sim: number }> = [];
        for (let i = 0; i < this.vectorMeta.count; i++) {
          const v = this.vectors[i];
          let dot = 0;
          for (let d = 0; d < 1024; d++) {
            dot += qVec[d] * v[d];
          }
          scored.push({ id: this.vectorMeta.chunks[i].chunk_id, sim: dot });
        }
        scored.sort((a, b) => b.sim - a.sim);
        scored.forEach((item, rank) => {
          semScoreMap.set(item.id, item.sim);
          // Keep top semantic matches with meaningful similarity
          if (rank < 35 && item.sim > 0.24) {
            semRankMap.set(item.id, rank);
          }
        });
      }
    }

    // 3. Reciprocal Rank Fusion (RRF)
    const RRF_K = 60;
    const candidateIds = new Set<string>([...lexRankMap.keys(), ...semRankMap.keys()]);
    const hits: SearchHit[] = [];

    for (const cid of candidateIds) {
      const chunk = this.chunkMap.get(cid);
      if (!chunk) continue;
      const doc = this.docMap.get(chunk.doc_id);
      if (!doc || !this.matchesFilters(doc, chunk, filters)) continue;

      const lRank = lexRankMap.get(cid);
      const sRank = semRankMap.get(cid);
      let rrf = 0;
      if (lRank !== undefined) rrf += 1 / (RRF_K + lRank + 1);
      if (sRank !== undefined) rrf += 1 / (RRF_K + sRank + 1);

      const matchType: SearchHit['matchType'] =
        lRank !== undefined && sRank !== undefined
          ? 'ambas'
          : lRank !== undefined
            ? 'exacta'
            : 'conceptual';

      hits.push({
        chunk,
        doc,
        score: rrf,
        matchType,
        matchedTerms: highlightTerms.length > 0 ? highlightTerms : baseTerms,
      });
    }

    hits.sort((a, b) => b.score - a.score);

    return {
      hits: hits.slice(0, limit),
      mode: usedSemantic ? 'hibrida' : 'lexica',
      expandedTerms: highlightTerms,
      semanticNote: usedSemantic
        ? undefined
        : 'Modo léxico activo (sin conexión al endpoint semántico)',
    };
  }
}
