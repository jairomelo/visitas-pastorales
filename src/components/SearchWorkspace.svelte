<script lang="ts">
  import { onMount } from 'svelte';
  import {
    DOC_TYPE_LABELS,
    TRANSCRIPTION_TYPE_LABELS,
    buildAcademicCitation,
    extractSnippetSegments,
  } from '../lib/citations';
  import { HybridSearchEngine, type SearchFilters, type SearchHit } from '../lib/search';
  import type { CorpusData, QuestionItem } from '../lib/types';

  export let corpus: CorpusData;
  export let questions: QuestionItem[];

  let query = '';
  let filterCurato = '';
  let filterDocType = '';
  let filterTag = '';
  let filterResearcher = '';
  let textLayer: 'normalized' | 'verbatim' = 'normalized';

  let engine: HybridSearchEngine | null = null;
  let hits: SearchHit[] = [];
  let searchMode: 'hibrida' | 'lexica' = 'lexica';
  let semanticNote = '';
  let isSearching = false;
  let hasActiveSearch = false;
  let copiedChunkId = '';
  let statusMessage = '';
  let activeQuestionId = '';

  const curatos = corpus.documents.map((d) => ({
    value: d.curato,
    label: `${d.curato_display} (${d.year})`,
  }));

  const researchers = Array.from(new Set(corpus.documents.map((d) => d.researcher)));
  const thematicEntries = Object.entries(corpus.thematic_tags);

  onMount(() => {
    engine = new HybridSearchEngine(corpus);
    // Read URL query param ?q= or ?tema= if linked from another view
    const params = new URLSearchParams(window.location.search);
    const qParam = params.get('q') ?? '';
    const tagParam = params.get('tema') ?? '';
    const curatoParam = params.get('curato') ?? '';
    if (qParam || tagParam || curatoParam) {
      query = qParam;
      filterTag = tagParam;
      filterCurato = curatoParam;
      void runSearch();
    } else {
      // Pre-warm vector index silently
      void engine.ensureVectorsLoaded();
    }
  });

  function currentFilters(): SearchFilters {
    return {
      curato: filterCurato || undefined,
      docType: filterDocType || undefined,
      thematicTag: filterTag || undefined,
      researcher: filterResearcher || undefined,
    };
  }

  async function runSearch() {
    if (!engine) return;
    const filters = currentFilters();
    const hasFilter = Boolean(
      query.trim() || filters.curato || filters.docType || filters.thematicTag || filters.researcher
    );
    hasActiveSearch = hasFilter;

    if (!hasFilter) {
      hits = [];
      statusMessage = `Mostrando los ${corpus.documents.length} documentos del corpus.`;
      return;
    }

    isSearching = true;
    try {
      const res = await engine.search(query, filters, 40);
      hits = res.hits;
      searchMode = res.mode;
      semanticNote = res.semanticNote ?? '';
      statusMessage = `${hits.length} pasaje${hits.length === 1 ? '' : 's'} encontrado${hits.length === 1 ? '' : 's'} (${res.mode === 'hibrida' ? 'búsqueda híbrida' : 'búsqueda léxica'}).`;
    } finally {
      isSearching = false;
    }
  }

  function handleSubmit(event: SubmitEvent) {
    event.preventDefault();
    activeQuestionId = '';
    void runSearch();
  }

  function selectQuestion(q: QuestionItem) {
    activeQuestionId = q.id;
    query = q.query;
    filterTag = '';
    void runSearch();
  }

  function resetAll() {
    query = '';
    filterCurato = '';
    filterDocType = '';
    filterTag = '';
    filterResearcher = '';
    activeQuestionId = '';
    semanticNote = '';
    void runSearch();
  }

  async function copyCitation(hit: SearchHit) {
    const origin = typeof window !== 'undefined' ? window.location.origin : undefined;
    const cite = buildAcademicCitation(hit.doc, hit.chunk, origin);
    try {
      await navigator.clipboard.writeText(cite);
      copiedChunkId = hit.chunk.chunk_id;
      statusMessage = `Cita copiada para ${hit.doc.curato}, ${hit.chunk.section_title}.`;
      setTimeout(() => {
        if (copiedChunkId === hit.chunk.chunk_id) copiedChunkId = '';
      }, 2500);
    } catch {
      statusMessage = 'No se pudo copiar automáticamente al portapapeles.';
    }
  }

  function matchBadgeLabel(type: SearchHit['matchType']): string {
    if (type === 'ambas') return 'Exacta + Conceptual';
    if (type === 'conceptual') return 'Conceptual';
    return 'Exacta';
  }

  function matchBadgeClass(type: SearchHit['matchType']): string {
    if (type === 'ambas') return 'badge badge-accent';
    if (type === 'conceptual') return 'badge badge-teal';
    return 'badge';
  }
</script>

<section class="hero card">
  <div class="hero-top">
    <div>
      <h1>Buscador híbrido y archivo documental</h1>
      <p class="lead">
        Explora <strong>9 documentos</strong> (1778–1784) de las visitas pastorales del obispo
        Joseph Gregorio Alonso de Ortigosa en el obispado de Antequera (Oaxaca), procedentes del
        Archivo General de Indias (<em>AGI, México, 2588</em>).
      </p>
    </div>
    <div class="corpus-stats" aria-label="Resumen del corpus">
      <div class="stat-box">
        <span class="stat-num">{corpus.documents.length}</span>
        <span class="stat-label">Documentos</span>
      </div>
      <div class="stat-box">
        <span class="stat-num">{corpus.documents.reduce((acc, d) => acc + d.chunks.length, 0)}</span>
        <span class="stat-label">Pasajes indexados</span>
      </div>
    </div>
  </div>

  <form class="search-form" on:submit={handleSubmit} role="search" aria-label="Buscar en el corpus">
    <div class="search-row">
      <div class="search-input-wrap">
        <label for="search-query">Consulta léxica o conceptual</label>
        <input
          id="search-query"
          type="search"
          bind:value={query}
          maxlength="300"
          placeholder="Ej. dinero prestado por cofradías, azotes en Tabaá, escuelas de castellano..."
        />
      </div>
      <div class="search-actions">
        <button type="submit" class="btn btn-primary" disabled={isSearching}>
          {isSearching ? 'Buscando…' : 'Buscar'}
        </button>
        {#if hasActiveSearch}
          <button type="button" class="btn" on:click={resetAll}>Limpiar</button>
        {/if}
      </div>
    </div>

    <div class="filters-grid">
      <div>
        <label for="filter-curato">Curato / Sede</label>
        <select id="filter-curato" bind:value={filterCurato} on:change={() => void runSearch()}>
          <option value="">Todos los curatos (9)</option>
          {#each curatos as c}
            <option value={c.value}>{c.label}</option>
          {/each}
        </select>
      </div>

      <div>
        <label for="filter-doctype">Tipo documental</label>
        <select id="filter-doctype" bind:value={filterDocType} on:change={() => void runSearch()}>
          <option value="">Todos los tipos</option>
          <option value="auto_visita">Auto de visita</option>
          <option value="informe">Informe parroquial</option>
        </select>
      </div>

      <div>
        <label for="filter-tag">Eje temático</label>
        <select id="filter-tag" bind:value={filterTag} on:change={() => void runSearch()}>
          <option value="">Todos los ejes (11)</option>
          {#each thematicEntries as [key, label]}
            <option value={key}>{label}</option>
          {/each}
        </select>
      </div>

      <div>
        <label for="filter-researcher">Transcripción / Investigador</label>
        <select id="filter-researcher" bind:value={filterResearcher} on:change={() => void runSearch()}>
          <option value="">Todas las atribuciones</option>
          {#each researchers as r}
            <option value={r}>{r}</option>
          {/each}
        </select>
      </div>
    </div>
  </form>

  <div class="questions-block">
    <p class="questions-heading">Preguntas analíticas de investigación (campos del equipo INAH):</p>
    <div class="questions-list">
      {#each questions as q}
        <button
          type="button"
          class="question-chip"
          aria-pressed={activeQuestionId === q.id}
          on:click={() => selectQuestion(q)}
        >
          {q.question}
        </button>
      {/each}
    </div>
  </div>
</section>

<div class="status-bar" aria-live="polite">
  <span>{statusMessage || `Mostrando ${corpus.documents.length} documentos listos para consulta.`}</span>
  {#if hasActiveSearch}
    <div class="layer-toggle" role="group" aria-label="Capa textual mostrada en fragmentos">
      <button
        type="button"
        class="btn btn-sm"
        aria-pressed={textLayer === 'normalized'}
        on:click={() => (textLayer = 'normalized')}
      >
        Lectura normalizada
      </button>
      <button
        type="button"
        class="btn btn-sm"
        aria-pressed={textLayer === 'verbatim'}
        on:click={() => (textLayer = 'verbatim')}
      >
        Transcripción original
      </button>
    </div>
  {/if}
</div>

{#if semanticNote && hasActiveSearch && query.trim()}
  <p class="semantic-note">{semanticNote}</p>
{/if}

{#if hasActiveSearch}
  {#if hits.length === 0 && !isSearching}
    <section class="card empty-state">
      <h2>Sin pasajes coincidentes</h2>
      <p>
        No se encontraron fragmentos con los criterios actuales. Prueba términos coloniales alternativos
        (por ejemplo, <em>réditos</em>, <em>obvenciones</em>, <em>naturales</em> o <em>mayordomos</em>)
        o limpia los filtros.
      </p>
      <button type="button" class="btn" on:click={resetAll}>Restablecer búsqueda</button>
    </section>
  {:else}
    <section aria-label="Resultados de búsqueda" class="results-list">
      {#each hits as hit (hit.chunk.chunk_id)}
        {@const rawText =
          textLayer === 'verbatim' ? hit.chunk.verbatim_text : hit.chunk.normalized_text}
        {@const segments = extractSnippetSegments(rawText, hit.matchedTerms, 300)}
        <article class="card result-card">
          <div class="result-meta-top">
            <div class="badges-row">
              {#if query.trim()}
                <span class={matchBadgeClass(hit.matchType)}>
                  {matchBadgeLabel(hit.matchType)}
                </span>
              {/if}
              <span class="badge">{hit.doc.curato} · {hit.doc.year}</span>
              <span class="badge">Folio {hit.chunk.folio_label}</span>
              <span class="badge">{DOC_TYPE_LABELS[hit.doc.doc_type] ?? hit.doc.doc_type}</span>
            </div>
            <span class="researcher-note">
              {hit.doc.attributed ? `Transcripción: ${hit.doc.researcher}` : hit.doc.researcher}
            </span>
          </div>

          <h2 class="result-title">
            <a href={`/documento/${hit.doc.slug}#${hit.chunk.chunk_id}`}>
              {hit.doc.title} — {hit.chunk.section_title}
            </a>
          </h2>

          <p class="snippet-text">
            {#each segments as seg}
              {#if seg.highlight}
                <mark>{seg.text}</mark>
              {:else}
                {seg.text}
              {/if}
            {/each}
          </p>

          {#if hit.chunk.thematic_tags.length > 0}
            <div class="tags-row">
              {#each hit.chunk.thematic_tags.slice(0, 5) as tag}
                <button
                  type="button"
                  class="tag-pill"
                  on:click={() => {
                    filterTag = tag;
                    void runSearch();
                  }}
                >
                  {corpus.thematic_tags[tag] ?? tag}
                </button>
              {/each}
            </div>
          {/if}

          <div class="result-actions">
            <a class="btn btn-primary btn-sm" href={`/documento/${hit.doc.slug}#${hit.chunk.chunk_id}`}>
              Abrir en el lector
            </a>
            <button
              type="button"
              class="btn btn-sm"
              on:click={() => void copyCitation(hit)}
            >
              {copiedChunkId === hit.chunk.chunk_id ? 'Cita copiada' : 'Copiar cita'}
            </button>
          </div>
        </article>
      {/each}
    </section>
  {/if}
{:else}
  <section aria-label="Documentos del corpus">
    <div class="section-header">
      <h2>Documentos del corpus en orden cronológico (1778–1784)</h2>
      <p>
        Selecciona un documento para abrir el lector paleográfico con conmutador de lectura
        normalizada, navegación por folio y pasajes relacionados.
      </p>
    </div>

    <div class="docs-grid">
      {#each corpus.documents as doc}
        <article class="card doc-card">
          <div class="badges-row">
            <span class="badge badge-accent">#{doc.itinerary_order} · {doc.year}</span>
            <span class="badge">{DOC_TYPE_LABELS[doc.doc_type] ?? doc.doc_type}</span>
            <span class="badge">{TRANSCRIPTION_TYPE_LABELS[doc.transcription_type] ?? doc.transcription_type}</span>
          </div>

          <h3 class="doc-title">
            <a href={`/documento/${doc.slug}`}>{doc.title}</a>
          </h3>

          <p class="doc-meta">
            <strong>Archivo:</strong> {doc.archive_ref}<br />
            <strong>Fecha:</strong> {doc.date_display}<br />
            <strong>Atribución:</strong> {doc.researcher} ({doc.license})
          </p>

          <div class="doc-counts">
            <span>{doc.chunks.length} secciones/pasajes</span>
            <span>·</span>
            <span>{doc.actor_count} actores vinculados</span>
          </div>

          <div class="tags-row">
            {#each doc.thematic_tags.slice(0, 4) as tag}
              <button
                type="button"
                class="tag-pill"
                on:click={() => {
                  filterTag = tag;
                  void runSearch();
                }}
              >
                {corpus.thematic_tags[tag] ?? tag}
              </button>
            {/each}
          </div>

          <div class="doc-footer">
            <a class="btn btn-primary btn-sm" href={`/documento/${doc.slug}`}>Leer documento</a>
            <a class="btn btn-sm" href={`/mapa?curato=${encodeURIComponent(doc.curato)}`}>Ver en mapa</a>
          </div>
        </article>
      {/each}
    </div>
  </section>
{/if}

<style>
  .hero {
    margin-bottom: 1.25rem;
  }

  .hero-top {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 1rem;
    align-items: flex-start;
    margin-bottom: 1rem;
  }

  .lead {
    margin: 0;
    color: var(--ink-secondary);
    max-width: 72ch;
  }

  .corpus-stats {
    display: flex;
    gap: 0.75rem;
  }

  .stat-box {
    background: var(--bg-subtle);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 0.55rem 0.9rem;
    text-align: center;
    min-width: 96px;
  }

  .stat-num {
    display: block;
    font-family: var(--font-serif);
    font-size: 1.5rem;
    font-weight: 700;
    color: var(--accent);
    line-height: 1.1;
  }

  .stat-label {
    font-size: 0.76rem;
    color: var(--ink-secondary);
    font-weight: 600;
  }

  .search-form {
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .search-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: flex-end;
  }

  .search-input-wrap {
    flex: 1 1 320px;
  }

  .search-actions {
    display: flex;
    gap: 0.5rem;
  }

  .filters-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 0.75rem;
  }

  .questions-block {
    margin-top: 1.15rem;
    padding-top: 1rem;
    border-top: 1px solid var(--border);
  }

  .questions-heading {
    margin: 0 0 0.55rem;
    font-size: 0.86rem;
    font-weight: 700;
    color: var(--ink-secondary);
  }

  .questions-list {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
  }

  .question-chip {
    background: var(--bg-subtle);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 0.4rem 0.8rem;
    font-size: 0.83rem;
    font-family: var(--font-sans);
    cursor: pointer;
    text-align: left;
    line-height: 1.3;
  }

  .question-chip:hover {
    border-color: var(--accent);
    background: var(--accent-soft);
  }

  .question-chip[aria-pressed='true'] {
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
  }

  .status-bar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
    margin-bottom: 0.9rem;
    font-size: 0.9rem;
    color: var(--ink-secondary);
    font-weight: 600;
  }

  .layer-toggle {
    display: inline-flex;
    gap: 0.35rem;
  }

  .btn-sm {
    min-height: 36px;
    padding: 0.35rem 0.75rem;
    font-size: 0.84rem;
  }

  .semantic-note {
    margin: -0.4rem 0 1rem;
    font-size: 0.83rem;
    color: var(--ink-muted);
  }

  .results-list {
    display: flex;
    flex-direction: column;
    gap: 0.95rem;
  }

  .result-card {
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
  }

  .result-meta-top {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.5rem;
    align-items: center;
  }

  .badges-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
  }

  .researcher-note {
    font-size: 0.82rem;
    color: var(--ink-muted);
  }

  .result-title {
    font-size: 1.18rem;
    margin: 0;
  }

  .snippet-text {
    margin: 0;
    font-family: var(--font-serif);
    font-size: 1.03rem;
    line-height: 1.65;
    color: var(--ink-primary);
  }

  .tags-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
  }

  .tag-pill {
    border: 1px solid var(--border);
    background: var(--bg-page);
    color: var(--ink-secondary);
    font-size: 0.77rem;
    padding: 0.2rem 0.55rem;
    border-radius: 4px;
    cursor: pointer;
    font-family: var(--font-sans);
  }

  .tag-pill:hover {
    border-color: var(--accent);
    color: var(--accent);
  }

  .result-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-top: 0.2rem;
  }

  .section-header {
    margin-bottom: 1rem;
  }

  .section-header p {
    margin: 0;
    color: var(--ink-secondary);
  }

  .docs-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
    gap: 1rem;
  }

  .doc-card {
    display: flex;
    flex-direction: column;
    gap: 0.65rem;
  }

  .doc-title {
    margin: 0;
    font-size: 1.15rem;
  }

  .doc-meta {
    margin: 0;
    font-size: 0.86rem;
    color: var(--ink-secondary);
    line-height: 1.5;
  }

  .doc-counts {
    display: flex;
    gap: 0.45rem;
    font-size: 0.83rem;
    font-weight: 600;
    color: var(--teal);
  }

  .doc-footer {
    margin-top: auto;
    padding-top: 0.4rem;
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
  }

  .empty-state {
    text-align: left;
  }
</style>
