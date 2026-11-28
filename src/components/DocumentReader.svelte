<script lang="ts">
  import { onMount } from 'svelte';
  import {
    DOC_TYPE_LABELS,
    TRANSCRIPTION_TYPE_LABELS,
    buildAcademicCitation,
  } from '../lib/citations';
  import type {
    ActorRecord,
    CorpusChunk,
    CorpusDocument,
    DocumentPlaceMention,
    RelatedPassage,
  } from '../lib/types';

  export let doc: CorpusDocument;
  export let thematicTags: Record<string, string>;
  export let docActors: ActorRecord[];
  export let docPlaces: DocumentPlaceMention[] = [];
  export let relatedByChunk: Record<string, RelatedPassage[]>;
  export let prevDoc: { slug: string; title: string } | null = null;
  export let nextDoc: { slug: string; title: string } | null = null;

  const PLACE_TYPE_LABELS: Record<string, string> = {
    cabecera: 'Cabecera',
    sujeto: 'Pueblo sujeto',
    informe: 'Informe',
  };

  let textLayer: 'normalized' | 'verbatim' = 'normalized';
  let activeChunkId = doc.chunks[0]?.chunk_id ?? '';
  let copiedId = '';
  let liveStatus = '';

  onMount(() => {
    const syncHash = () => {
      const h = window.location.hash.replace(/^#/, '');
      if (h && doc.chunks.some((c) => c.chunk_id === h)) {
        activeChunkId = h;
      }
    };
    syncHash();
    window.addEventListener('hashchange', syncHash);
    return () => window.removeEventListener('hashchange', syncHash);
  });

  async function copyCitation(chunk?: CorpusChunk) {
    const origin = typeof window !== 'undefined' ? window.location.origin : undefined;
    const text = buildAcademicCitation(doc, chunk, origin);
    const key = chunk ? chunk.chunk_id : 'doc';
    try {
      await navigator.clipboard.writeText(text);
      copiedId = key;
      liveStatus = chunk
        ? `Cita copiada para ${chunk.section_title} (f. ${chunk.folio_label}).`
        : `Cita general copiada para ${doc.title}.`;
      setTimeout(() => {
        if (copiedId === key) copiedId = '';
      }, 2500);
    } catch {
      liveStatus = 'No se pudo copiar al portapapeles.';
    }
  }
</script>

<nav class="breadcrumb" aria-label="Ruta de navegación">
  <a href="/">← Volver al buscador y corpus</a>
  <span>/</span>
  <span>{doc.curato_display} ({doc.year})</span>
</nav>

<header class="card doc-header">
  <div class="badges-row">
    <span class="badge badge-accent">Itinerario #{doc.itinerary_order}</span>
    <span class="badge">{DOC_TYPE_LABELS[doc.doc_type] ?? doc.doc_type}</span>
    <span class="badge">{TRANSCRIPTION_TYPE_LABELS[doc.transcription_type] ?? doc.transcription_type}</span>
    <span class="badge badge-teal">Licencia {doc.license}</span>
  </div>

  <h1>{doc.title}</h1>

  <dl class="meta-grid">
    <div>
      <dt>Referencia de archivo</dt>
      <dd>{doc.archive_ref}</dd>
    </div>
    <div>
      <dt>Fecha documental</dt>
      <dd>{doc.date_display}</dd>
    </div>
    <div>
      <dt>Atribución de transcripción</dt>
      <dd>{doc.researcher}</dd>
    </div>
    <div>
      <dt>Archivo fuente</dt>
      <dd><code>{doc.source_file}</code></dd>
    </div>
  </dl>

  <div class="header-controls">
    <div class="layer-switch" role="group" aria-label="Modo de lectura textual">
      <button
        type="button"
        class="btn"
        aria-pressed={textLayer === 'normalized'}
        on:click={() => {
          textLayer = 'normalized';
          liveStatus = 'Mostrando lectura normalizada.';
        }}
      >
        Lectura normalizada
      </button>
      <button
        type="button"
        class="btn"
        aria-pressed={textLayer === 'verbatim'}
        on:click={() => {
          textLayer = 'verbatim';
          liveStatus = 'Mostrando transcripción original.';
        }}
      >
        Transcripción original
      </button>
    </div>

    <div class="header-links">
      <button type="button" class="btn" on:click={() => void copyCitation()}>
        {copiedId === 'doc' ? 'Cita general copiada' : 'Copiar cita del documento'}
      </button>
      <a class="btn" href={`/mapa?curato=${encodeURIComponent(doc.curato)}`}>Ver en mapa</a>
    </div>
  </div>

  {#if doc.editorial_notes.length > 0}
    <aside class="editorial-callout" aria-label="Notas editoriales del documento">
      <strong>Notas editoriales (aparato moderno):</strong>
      <ul>
        {#each doc.editorial_notes as note}
          <li>{note}</li>
        {/each}
      </ul>
    </aside>
  {/if}
</header>

<div class="sr-only" aria-live="polite">{liveStatus}</div>

<div class="reader-layout">
  <aside class="reader-sidebar" aria-label="Navegación por folios, actores y lugares del documento">
    <section class="card sidebar-block">
      <h2>Índice y folios ({doc.chunks.length})</h2>
      <ol class="folio-nav">
        {#each doc.chunks as chunk}
          <li>
            <a
              href={`#${chunk.chunk_id}`}
              aria-current={activeChunkId === chunk.chunk_id ? 'location' : undefined}
              on:click={() => (activeChunkId = chunk.chunk_id)}
            >
              <span class="folio-pill">{chunk.folio_label}</span>
              <span class="folio-title">{chunk.section_title}</span>
            </a>
          </li>
        {/each}
      </ol>
    </section>

    <section class="card sidebar-block">
      <h2>Actores mencionados ({docActors.length})</h2>
      {#if docActors.length === 0}
        <p class="muted-text">No se identificaron actores con nombre propio en este documento.</p>
      {:else}
        <ul class="actor-mini-list">
          {#each docActors as actor}
            <li>
              <a href={`/actores#${actor.actor_id}`}>
                <strong>{actor.canonical_name}</strong>
              </a>
              <span class="actor-role">{actor.primary_role}</span>
            </li>
          {/each}
        </ul>
      {/if}
    </section>

    <section class="card sidebar-block">
      <h2>Lugares mencionados ({docPlaces.length})</h2>
      {#if docPlaces.length === 0}
        <p class="muted-text">No se identificaron lugares del gacetero en este documento.</p>
      {:else}
        <ul class="actor-mini-list">
          {#each docPlaces as place}
            <li>
              <a href={`/mapa?curato=${encodeURIComponent(place.curato)}`}>
                <strong>{place.curato}</strong>
              </a>
              <span class="actor-role">
                {PLACE_TYPE_LABELS[place.place_type] ?? place.place_type}
                {#if place.partido} · Partido de {place.partido}{/if}
              </span>
              <div class="place-mentions-links">
                {#each place.mentions.slice(0, 4) as pm}
                  <a
                    class="place-chunk-link"
                    href={`#${pm.chunk_id}`}
                    on:click={() => (activeChunkId = pm.chunk_id)}
                  >
                    f. {pm.folio}
                  </a>
                {/each}
                {#if place.mentions.length > 4}
                  <span class="actor-role">+{place.mentions.length - 4} más</span>
                {/if}
              </div>
            </li>
          {/each}
        </ul>
      {/if}
    </section>
  </aside>

  <div class="chunks-column">
    {#each doc.chunks as chunk (chunk.chunk_id)}
      {@const related = relatedByChunk[chunk.chunk_id] ?? []}
      <article
        id={chunk.chunk_id}
        class="card chunk-card"
        class:is-targeted={activeChunkId === chunk.chunk_id}
      >
        <div class="chunk-header">
          <div>
            <span class="badge">Folio {chunk.folio_label}</span>
            <h2 class="chunk-title">{chunk.section_title}</h2>
          </div>
          <button
            type="button"
            class="btn btn-sm"
            on:click={() => void copyCitation(chunk)}
          >
            {copiedId === chunk.chunk_id ? 'Cita copiada' : 'Copiar cita'}
          </button>
        </div>

        <div class="transcript-body" class:is-verbatim={textLayer === 'verbatim'}>
          {#each (textLayer === 'verbatim' ? chunk.verbatim_text : chunk.normalized_text).split('\n\n') as para}
            <p>{para}</p>
          {/each}
        </div>

        {#if chunk.editorial_notes.length > 0}
          <div class="chunk-editorial">
            <strong>Nota editorial (comentario moderno):</strong>
            {#each chunk.editorial_notes as note}
              <p>{note}</p>
            {/each}
          </div>
        {/if}

        <div class="chunk-footer">
          {#if chunk.thematic_tags.length > 0}
            <div class="tags-row" aria-label="Ejes temáticos del pasaje">
              {#each chunk.thematic_tags as tag}
                <a class="tag-pill" href={`/?tema=${encodeURIComponent(tag)}`}>
                  {thematicTags[tag] ?? tag}
                </a>
              {/each}
            </div>
          {/if}

          {#if chunk.actors.length > 0}
            <div class="chunk-actors">
              <strong>Actores:</strong>
              {#each chunk.actors as act, idx}
                <a href={`/actores#${act.actor_id}`}>{act.canonical_name}</a>{idx < chunk.actors.length - 1 ? ', ' : ''}
              {/each}
            </div>
          {/if}

          {#if related.length > 0}
            <details class="related-details">
              <summary>Pasajes relacionados en otros curatos ({related.length})</summary>
              <ul class="related-list">
                {#each related as rel}
                  <li>
                    <a href={`/documento/${rel.doc_id}#${rel.chunk_id}`}>
                      <strong>{rel.curato_display} ({rel.year})</strong> — {rel.section_title}
                      <span class="badge">f. {rel.folio_label}</span>
                    </a>
                    <span class="rel-score">Similitud: {Math.round(rel.score * 100)}%</span>
                  </li>
                {/each}
              </ul>
            </details>
          {/if}
        </div>
      </article>
    {/each}

    <nav class="doc-pagination" aria-label="Documentos contiguos del itinerario">
      {#if prevDoc}
        <a class="btn" href={`/documento/${prevDoc.slug}`}>← {prevDoc.title}</a>
      {:else}
        <span></span>
      {/if}
      {#if nextDoc}
        <a class="btn" href={`/documento/${nextDoc.slug}`}>{nextDoc.title} →</a>
      {/if}
    </nav>
  </div>
</div>

<style>
  .breadcrumb {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    font-size: 0.88rem;
    margin-bottom: 1rem;
    color: var(--ink-secondary);
  }

  .doc-header {
    margin-bottom: 1.25rem;
  }

  .badges-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    margin-bottom: 0.65rem;
  }

  .meta-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 0.75rem 1.25rem;
    margin: 0.75rem 0 1rem;
    padding: 0.85rem 1rem;
    background: var(--bg-subtle);
    border-radius: var(--radius);
    border: 1px solid var(--border);
  }

  .meta-grid dt {
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    color: var(--ink-muted);
  }

  .meta-grid dd {
    margin: 0.15rem 0 0;
    font-size: 0.92rem;
    color: var(--ink-primary);
  }

  .header-controls {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.75rem;
    align-items: center;
  }

  .layer-switch,
  .header-links {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }

  .editorial-callout {
    margin-top: 1rem;
    padding: 0.8rem 1rem;
    background: var(--amber-soft);
    border-left: 4px solid var(--amber);
    border-radius: 4px;
    font-size: 0.9rem;
  }

  .editorial-callout ul {
    margin: 0.35rem 0 0;
    padding-left: 1.2rem;
  }

  .reader-layout {
    display: grid;
    grid-template-columns: minmax(250px, 310px) 1fr;
    gap: 1.25rem;
    align-items: start;
  }

  @media (max-width: 900px) {
    .reader-layout {
      grid-template-columns: 1fr;
    }
  }

  .reader-sidebar {
    display: flex;
    flex-direction: column;
    gap: 0.85rem;
    position: sticky;
    top: 1rem;
    max-height: calc(100vh - 2rem);
    overflow-y: auto;
    overscroll-behavior: contain;
    padding-right: 0.25rem;
  }

  @media (max-width: 900px) {
    .reader-sidebar {
      position: static;
      max-height: none;
      overflow-y: visible;
      padding-right: 0;
    }
  }

  .sidebar-block h2 {
    font-size: 1.08rem;
    margin-bottom: 0.65rem;
  }

  .folio-nav {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
    max-height: 30vh;
    overflow-y: auto;
  }

  .folio-nav a {
    display: flex;
    gap: 0.5rem;
    align-items: baseline;
    text-decoration: none;
    color: var(--ink-primary);
    padding: 0.35rem 0.5rem;
    border-radius: 4px;
    font-size: 0.85rem;
    border: 1px solid transparent;
  }

  .folio-nav a:hover {
    background: var(--bg-subtle);
  }

  .folio-nav a[aria-current='location'] {
    background: var(--accent-soft);
    border-color: #dfbdb5;
    font-weight: 700;
  }

  .folio-pill {
    font-family: var(--font-mono);
    font-size: 0.74rem;
    color: var(--accent);
    white-space: nowrap;
    font-weight: 700;
  }

  .actor-mini-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .actor-mini-list li {
    display: flex;
    flex-direction: column;
    font-size: 0.86rem;
    border-bottom: 1px solid var(--border);
    padding-bottom: 0.35rem;
  }

  .actor-role {
    font-size: 0.78rem;
    color: var(--ink-muted);
  }

  .place-mentions-links {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem;
    margin-top: 0.25rem;
    align-items: center;
  }

  .place-chunk-link {
    font-family: var(--font-mono);
    font-size: 0.73rem;
    padding: 0.1rem 0.4rem;
    border-radius: 3px;
    border: 1px solid var(--border);
    background: var(--bg-page);
    color: var(--teal);
    text-decoration: none;
  }

  .place-chunk-link:hover {
    border-color: var(--teal);
    background: var(--teal-soft);
  }

  .chunks-column {
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .chunk-card {
    scroll-margin-top: 1.25rem;
  }

  .chunk-card.is-targeted {
    border-color: var(--accent);
    box-shadow: 0 0 0 2px rgba(125, 46, 30, 0.14);
  }

  .chunk-header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.75rem;
    margin-bottom: 0.75rem;
  }

  .chunk-title {
    margin: 0.35rem 0 0;
    font-size: 1.2rem;
  }

  .btn-sm {
    min-height: 36px;
    padding: 0.35rem 0.75rem;
    font-size: 0.84rem;
  }

  .transcript-body {
    font-family: var(--font-serif);
    font-size: 1.07rem;
    line-height: 1.75;
    color: var(--ink-primary);
  }

  .transcript-body.is-verbatim {
    font-family: var(--font-mono);
    font-size: 0.91rem;
    line-height: 1.72;
    background: var(--bg-page);
    padding: 0.85rem 1rem;
    border-radius: 4px;
    border: 1px solid var(--border);
  }

  .transcript-body p {
    margin: 0 0 0.85rem;
  }

  .transcript-body p:last-child {
    margin-bottom: 0;
  }

  .chunk-editorial {
    margin-top: 0.85rem;
    padding: 0.65rem 0.85rem;
    background: var(--amber-soft);
    border-left: 3px solid var(--amber);
    font-size: 0.86rem;
    border-radius: 3px;
  }

  .chunk-editorial p {
    margin: 0.25rem 0 0;
  }

  .chunk-footer {
    margin-top: 0.95rem;
    padding-top: 0.75rem;
    border-top: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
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
    text-decoration: none;
  }

  .tag-pill:hover {
    border-color: var(--accent);
    color: var(--accent);
  }

  .chunk-actors {
    font-size: 0.86rem;
    color: var(--ink-secondary);
  }

  .related-details {
    font-size: 0.88rem;
  }

  .related-details summary {
    cursor: pointer;
    font-weight: 700;
    color: var(--teal);
  }

  .related-list {
    margin: 0.5rem 0 0;
    padding-left: 1.2rem;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
  }

  .related-list li {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.5rem;
  }

  .rel-score {
    font-size: 0.8rem;
    color: var(--ink-muted);
  }

  .doc-pagination {
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.75rem;
    margin-top: 0.5rem;
  }

  .muted-text {
    color: var(--ink-muted);
    font-size: 0.88rem;
    margin: 0;
  }
</style>
