<script lang="ts">
  import { onMount } from 'svelte';
  import { CLERO_LABELS, stripDiacritics } from '../lib/citations';
  import type { ActorRecord } from '../lib/types';

  export let actors: ActorRecord[];

  let searchTerm = '';
  let cleroFilter = '';
  let curatoFilter = '';
  let highlightedId = '';

  const curatos = Array.from(
    new Set(actors.flatMap((a) => a.mentions.map((m) => m.curato)))
  ).sort((a, b) => a.localeCompare(b, 'es'));

  onMount(() => {
    const syncHash = () => {
      highlightedId = window.location.hash.replace(/^#/, '');
    };
    syncHash();
    window.addEventListener('hashchange', syncHash);
    return () => window.removeEventListener('hashchange', syncHash);
  });

  $: filteredActors = actors.filter((a) => {
    if (cleroFilter && a.tipo_clero !== cleroFilter) return false;
    if (curatoFilter && !a.mentions.some((m) => m.curato === curatoFilter)) return false;
    if (searchTerm.trim()) {
      const q = stripDiacritics(searchTerm.trim().toLowerCase());
      const haystack = stripDiacritics(
        [
          a.canonical_name,
          a.primary_role,
          a.bio_note,
          ...a.variants,
          ...a.mentions.map((m) => `${m.curato} ${m.rol} ${m.cita_textual}`),
        ]
          .join(' ')
          .toLowerCase()
      );
      if (!haystack.includes(q)) return false;
    }
    return true;
  });
</script>

<section class="card intro-card">
  <h1>Directorio prosopográfico de actores (1778–1784)</h1>
  <p class="lead">
    <strong>{actors.length} personas históricas</strong> identificadas y deduplicadas en el corpus con
    unificación de variantes ortográficas (<em>Ortigosa / Ortigoza / Ortigaza</em>, <em>Mejía / Megía / Mexía</em>,
    <em>Enríquez / Enriqyez</em>, <em>Arrazate / Arrázate</em>, <em>Corzo / Corso</em>) y citas
    verificadas folio por folio.
  </p>

  <div class="filters-grid">
    <div>
      <label for="actor-search">Buscar por nombre, variante, cargo o cita</label>
      <input
        id="actor-search"
        type="search"
        bind:value={searchTerm}
        placeholder="Ej. Ortigosa, Mejía, mayordomo, cacique..."
      />
    </div>

    <div>
      <label for="actor-clero">Categoría / tipo de clero</label>
      <select id="actor-clero" bind:value={cleroFilter}>
        <option value="">Todas las categorías</option>
        <option value="secular">Clero secular</option>
        <option value="regular">Clero regular</option>
        <option value="laico">Laico / Feligrés / Mayordomo</option>
        <option value="autoridad_civil">Autoridad civil / Justicia</option>
        <option value="desconocido">Sin especificar</option>
      </select>
    </div>

    <div>
      <label for="actor-curato">Curato donde aparece</label>
      <select id="actor-curato" bind:value={curatoFilter}>
        <option value="">Todos los curatos</option>
        {#each curatos as c}
          <option value={c}>{c}</option>
        {/each}
      </select>
    </div>
  </div>
</section>

<div class="status-bar" aria-live="polite">
  Mostrando {filteredActors.length} de {actors.length} actores registrados.
</div>

<section class="actors-grid" aria-label="Lista de actores históricos">
  {#each filteredActors as actor (actor.actor_id)}
    <article
      id={actor.actor_id}
      class="card actor-card"
      class:is-highlighted={highlightedId === actor.actor_id}
    >
      <div class="badges-row">
        <span class="badge badge-accent">{CLERO_LABELS[actor.tipo_clero] ?? actor.tipo_clero}</span>
        {#if actor.grado_academico}
          <span class="badge badge-teal">Grado: {actor.grado_academico}</span>
        {/if}
        <span class="badge">{actor.mention_count} mención{actor.mention_count === 1 ? '' : 'es'}</span>
      </div>

      <h2>{actor.canonical_name}</h2>
      <p class="role-line"><strong>Cargo / rol principal:</strong> {actor.primary_role}</p>

      {#if actor.variants.length > 1 || (actor.variants.length === 1 && actor.variants[0] !== actor.canonical_name)}
        <p class="variants-line">
          <strong>Grafías en las fuentes:</strong> {actor.variants.join(' · ')}
        </p>
      {/if}

      {#if actor.bio_note}
        <p class="bio-note">{actor.bio_note}</p>
      {/if}

      <div class="mentions-section">
        <h3>Menciones verificadas</h3>
        <ul class="mentions-list">
          {#each actor.mentions as m}
            <li>
              <div class="mention-head">
                <a href={`/documento/${m.doc_id}#${m.chunk_id}`}>
                  <strong>{m.curato} ({m.year})</strong> — {m.section_title}
                </a>
                <span class="badge">f. {m.folio}</span>
              </div>
              <blockquote class="mention-quote">«{m.cita_textual}»</blockquote>
            </li>
          {/each}
        </ul>
      </div>
    </article>
  {/each}
</section>

<style>
  .intro-card {
    margin-bottom: 1rem;
  }

  .lead {
    margin: 0 0 1rem;
    color: var(--ink-secondary);
    max-width: 78ch;
  }

  .filters-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 0.75rem;
  }

  .status-bar {
    margin-bottom: 0.9rem;
    font-size: 0.9rem;
    font-weight: 600;
    color: var(--ink-secondary);
  }

  .actors-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
    gap: 1rem;
  }

  @media (max-width: 500px) {
    .actors-grid {
      grid-template-columns: 1fr;
    }
  }

  .actor-card {
    scroll-margin-top: 1.25rem;
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
  }

  .actor-card.is-highlighted {
    border-color: var(--accent);
    box-shadow: 0 0 0 2px rgba(125, 46, 30, 0.16);
  }

  .badges-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
  }

  .actor-card h2 {
    margin: 0.15rem 0 0;
    font-size: 1.25rem;
  }

  .role-line,
  .variants-line,
  .bio-note {
    margin: 0;
    font-size: 0.89rem;
    color: var(--ink-secondary);
  }

  .bio-note {
    color: var(--ink-primary);
  }

  .mentions-section {
    margin-top: 0.4rem;
    padding-top: 0.65rem;
    border-top: 1px solid var(--border);
  }

  .mentions-section h3 {
    font-size: 0.96rem;
    margin-bottom: 0.45rem;
  }

  .mentions-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.65rem;
  }

  .mention-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.35rem;
    font-size: 0.85rem;
    align-items: center;
  }

  .mention-quote {
    margin: 0.25rem 0 0;
    padding: 0.45rem 0.65rem;
    border-left: 3px solid var(--border-strong);
    background: var(--bg-page);
    font-family: var(--font-serif);
    font-size: 0.92rem;
    color: var(--ink-primary);
  }
</style>
