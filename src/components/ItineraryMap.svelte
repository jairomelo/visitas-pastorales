<script lang="ts">
  import { onDestroy, onMount } from 'svelte';
  import maplibregl from 'maplibre-gl';
  import 'maplibre-gl/dist/maplibre-gl.css';
  import type { PlaceFeature, PlacesGeoJSON } from '../lib/types';

  export let places: PlacesGeoJSON;

  let mapContainer: HTMLDivElement;
  let map: maplibregl.Map | null = null;
  let markers: maplibregl.Marker[] = [];

  let yearFilter = 'all';
  let typeFilter = 'all';
  let selectedPlaceId = places.features[0]?.properties.place_id ?? '';
  let liveAnnouncement = '';
  let mapError = '';

  const PLACE_TYPE_LABELS: Record<string, string> = {
    cabecera: 'Cabecera de visita',
    sujeto: 'Pueblo sujeto',
    informe: 'Informe parroquial',
  };

  const PRECISION_LABELS: Record<string, string> = {
    hgis: 'HGIS de las Indias (exacta)',
    referencia_bibliografica: 'Referencia bibliográfica verificada',
    aproximada: 'Aproximada',
  };

  $: filteredFeatures = places.features.filter((f) => {
    const p = f.properties;
    if (yearFilter !== 'all' && String(p.year ?? '') !== yearFilter) return false;
    if (typeFilter !== 'all' && p.place_type !== typeFilter) return false;
    return true;
  });

  $: selectedFeature =
    places.features.find((f) => f.properties.place_id === selectedPlaceId) ??
    filteredFeatures[0] ??
    places.features[0];

  function selectPlace(feat: PlaceFeature, panMap = true) {
    selectedPlaceId = feat.properties.place_id;
    liveAnnouncement = `Seleccionado: ${feat.properties.curato}, ${PLACE_TYPE_LABELS[feat.properties.place_type]}.`;
    if (panMap && map) {
      map.flyTo({
        center: feat.geometry.coordinates,
        zoom: feat.properties.place_type === 'sujeto' ? 10.5 : 9.2,
        duration: 550,
      });
    }
    syncMarkers();
  }

  function buildGeoLines() {
    // 1. Chronological itinerary line across cabeceras + informe
    const visitStops = filteredFeatures
      .filter((f) => f.properties.place_type !== 'sujeto')
      .sort((a, b) => a.properties.itinerary_order - b.properties.itinerary_order);

    const itineraryCoords = visitStops.map((f) => f.geometry.coordinates);

    // 2. Subject-to-cabecera spider lines
    const cabeceraByName = new Map<string, [number, number]>();
    for (const f of places.features) {
      if (f.properties.place_type !== 'sujeto') {
        cabeceraByName.set(f.properties.curato, f.geometry.coordinates);
      }
    }
    const subjectLines = filteredFeatures
      .filter((f) => f.properties.place_type === 'sujeto' && f.properties.parent_curato)
      .map((f) => {
        const parentCoords = cabeceraByName.get(f.properties.parent_curato!);
        if (!parentCoords) return null;
        return {
          type: 'Feature' as const,
          geometry: {
            type: 'LineString' as const,
            coordinates: [parentCoords, f.geometry.coordinates],
          },
          properties: {},
        };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    return {
      itinerary: {
        type: 'FeatureCollection' as const,
        features:
          itineraryCoords.length >= 2
            ? [
                {
                  type: 'Feature' as const,
                  geometry: {
                    type: 'LineString' as const,
                    coordinates: itineraryCoords,
                  },
                  properties: {},
                },
              ]
            : [],
      },
      subjects: {
        type: 'FeatureCollection' as const,
        features: subjectLines,
      },
    };
  }

  function syncMarkers() {
    if (!map) return;
    for (const m of markers) m.remove();
    markers = [];

    for (const feat of filteredFeatures) {
      const p = feat.properties;
      const isSelected = p.place_id === selectedPlaceId;
      const el = document.createElement('button');
      el.type = 'button';
      el.className = `map-pin pin-${p.place_type} ${isSelected ? 'is-selected' : ''}`;
      el.setAttribute(
        'aria-label',
        `${p.curato} (${PLACE_TYPE_LABELS[p.place_type]}, ${p.year ?? ''})`
      );
      el.textContent = p.place_type === 'sujeto' ? '•' : String(p.itinerary_order);
      el.addEventListener('click', () => selectPlace(feat, true));

      const marker = new maplibregl.Marker({ element: el })
        .setLngLat(feat.geometry.coordinates)
        .addTo(map);
      markers.push(marker);
    }

    if (map.isStyleLoaded()) {
      const lines = buildGeoLines();
      const itSrc = map.getSource('itinerary-route') as maplibregl.GeoJSONSource | undefined;
      if (itSrc) itSrc.setData(lines.itinerary);
      const subSrc = map.getSource('subject-links') as maplibregl.GeoJSONSource | undefined;
      if (subSrc) subSrc.setData(lines.subjects);
    }
  }

  onMount(() => {
    // Check query param ?curato=
    const params = new URLSearchParams(window.location.search);
    const curatoParam = params.get('curato');
    if (curatoParam) {
      const match = places.features.find(
        (f) => f.properties.curato.toLowerCase() === curatoParam.toLowerCase()
      );
      if (match) selectedPlaceId = match.properties.place_id;
    }

    try {
      map = new maplibregl.Map({
        container: mapContainer,
        style: {
          version: 8,
          sources: {
            carto: {
              type: 'raster',
              tiles: [
                'https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png',
                'https://b.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png',
              ],
              tileSize: 256,
              attribution: '&copy; OpenStreetMap &copy; CARTO',
            },
          },
          layers: [
            {
              id: 'carto-base',
              type: 'raster',
              source: 'carto',
            },
          ],
        },
        center: [-95.65, 17.08],
        zoom: 7.2,
      });

      map.addControl(new maplibregl.NavigationControl(), 'top-right');

      map.on('load', () => {
        if (!map) return;
        const lines = buildGeoLines();
        map.addSource('itinerary-route', { type: 'geojson', data: lines.itinerary });
        map.addLayer({
          id: 'itinerary-route-line',
          type: 'line',
          source: 'itinerary-route',
          paint: {
            'line-color': '#7d2e1e',
            'line-width': 2.5,
            'line-dasharray': [3, 2],
            'line-opacity': 0.85,
          },
        });

        map.addSource('subject-links', { type: 'geojson', data: lines.subjects });
        map.addLayer({
          id: 'subject-links-line',
          type: 'line',
          source: 'subject-links',
          paint: {
            'line-color': '#1d4b4a',
            'line-width': 1.5,
            'line-dasharray': [2, 2],
            'line-opacity': 0.75,
          },
        });

        syncMarkers();
        if (curatoParam && selectedFeature) {
          selectPlace(selectedFeature, true);
        }
      });

      map.on('error', () => {
        // Non-fatal tile load error fallback
      });
    } catch {
      mapError = 'El lienzo cartográfico no pudo inicializarse en este navegador; utiliza la lista sincronizada lateral.';
    }
  });

  onDestroy(() => {
    for (const m of markers) m.remove();
    map?.remove();
  });

  function handleFilterChange() {
    if (
      filteredFeatures.length > 0 &&
      !filteredFeatures.some((f) => f.properties.place_id === selectedPlaceId)
    ) {
      selectedPlaceId = filteredFeatures[0].properties.place_id;
    }
    syncMarkers();
  }
</script>

<section class="card map-intro">
  <div class="intro-top">
    <div>
      <h1>Mapa e itinerario de la visita pastoral (1778–1784)</h1>
      <p class="lead">
        Recorrido del obispo Joseph Gregorio Alonso de Ortigosa por <strong>9 sedes</strong> y
        <strong>10 pueblos sujetos</strong> en el obispado de Antequera (Oaxaca y sur de Veracruz),
        con procedencia geohistórica de <strong>HGIS de las Indias</strong> y Fernando Navarro y Noriega (1963).
      </p>
    </div>

    <div class="legend" aria-label="Leyenda del mapa">
      <span class="legend-item"><span class="dot dot-cabecera"></span> Cabecera de visita (1–8)</span>
      <span class="legend-item"><span class="dot dot-sujeto"></span> Pueblo sujeto</span>
      <span class="legend-item"><span class="dot dot-informe"></span> Informe Tabaá (1784)</span>
    </div>
  </div>

  <div class="map-filters">
    <div>
      <label for="map-year">Año del itinerario</label>
      <select id="map-year" bind:value={yearFilter} on:change={handleFilterChange}>
        <option value="all">Todos los años (1778–1784)</option>
        <option value="1778">1778 (Tlacochahuaya, Yalalag)</option>
        <option value="1779">1779 (Acayucan, Chinameca)</option>
        <option value="1780">1780 (Guaxolotitlán)</option>
        <option value="1781">1781 (Nexapa, Tequisistlán, Huamelula)</option>
        <option value="1784">1784 (Informe de Tabaá)</option>
      </select>
    </div>

    <div>
      <label for="map-type">Tipo de asentamiento</label>
      <select id="map-type" bind:value={typeFilter} on:change={handleFilterChange}>
        <option value="all">Todos ({places.features.length})</option>
        <option value="cabecera">Cabeceras de visita (8)</option>
        <option value="sujeto">Pueblos sujetos (10)</option>
        <option value="informe">Informes parroquiales (1)</option>
      </select>
    </div>
  </div>
</section>

<div class="sr-only" aria-live="polite">{liveAnnouncement}</div>

<div class="map-workspace">
  <section class="card places-sidebar" aria-label="Lista de lugares del itinerario navegable por teclado">
    <h2>Lugares ({filteredFeatures.length})</h2>
    <ul class="places-list">
      {#each filteredFeatures as feat (feat.properties.place_id)}
        {@const p = feat.properties}
        <li>
          <button
            type="button"
            class="place-item"
            aria-current={selectedPlaceId === p.place_id ? 'true' : undefined}
            on:click={() => selectPlace(feat, true)}
          >
            <span class={`place-order type-${p.place_type}`}>
              {p.place_type === 'sujeto' ? 'S' : p.itinerary_order}
            </span>
            <span class="place-info">
              <strong>{p.curato}</strong>
              <span class="place-sub">
                {PLACE_TYPE_LABELS[p.place_type]}
                {#if p.parent_curato} · sujeto a {p.parent_curato}{/if}
                {#if p.year} · {p.year}{/if}
              </span>
            </span>
          </button>
        </li>
      {/each}
    </ul>
  </section>

  <div class="map-and-detail">
    <div class="card map-frame">
      {#if mapError}
        <p class="map-fallback">{mapError}</p>
      {/if}
      <div
        bind:this={mapContainer}
        class="map-canvas"
        role="region"
        aria-label="Mapa interactivo de curatos y pueblos sujetos de Oaxaca"
      ></div>
    </div>

    {#if selectedFeature}
      {@const sp = selectedFeature.properties}
      <article class="card detail-panel" aria-label="Ficha geohistórica del lugar seleccionado">
        <div class="detail-top">
          <div>
            <div class="badges-row">
              <span class="badge badge-accent">{PLACE_TYPE_LABELS[sp.place_type]}</span>
              {#if sp.year}
                <span class="badge">Visita {sp.year}</span>
              {/if}
              <span class="badge badge-teal">{sp.gazetteer}</span>
            </div>
            <h2>{sp.curato}</h2>
            {#if sp.alternate_names.length > 0}
              <p class="alt-names">
                <strong>Variantes / topónimos:</strong> {sp.alternate_names.join(' · ')}
              </p>
            {/if}
          </div>

          {#if sp.doc_id}
            <a class="btn btn-primary" href={`/documento/${sp.doc_id}`}>
              Abrir documento vinculado
            </a>
          {/if}
        </div>

        <dl class="geo-meta">
          <div>
            <dt>Obispado</dt>
            <dd>{sp.obispado}</dd>
          </div>
          <div>
            <dt>Partido</dt>
            <dd>{sp.partido || 'No registrado'}</dd>
          </div>
          <div>
            <dt>Intendencia</dt>
            <dd>{sp.intendencia}</dd>
          </div>
          <div>
            <dt>Coordenadas (Lon, Lat)</dt>
            <dd>
              <code>
                {selectedFeature.geometry.coordinates[0].toFixed(4)},
                {selectedFeature.geometry.coordinates[1].toFixed(4)}
              </code>
              <span class="precision-note">({PRECISION_LABELS[sp.coord_precision]})</span>
            </dd>
          </div>
          <div>
            <dt>Registro WHG / HGIS</dt>
            <dd>
              {#if sp.gazetteer_uri}
                <a href={sp.gazetteer_uri} target="_blank" rel="noopener noreferrer">
                  {sp.whg_id ?? sp.gazetteer_uri} ↗
                </a>
              {:else}
                <span>Sin URI asignada en WHG (coordenada histórica conservada)</span>
              {/if}
            </dd>
          </div>
          <div>
            <dt>Cobertura en el corpus</dt>
            <dd>{sp.chunk_count} pasajes · {sp.actor_count} actores vinculados</dd>
          </div>
        </dl>

        {#if sp.mentioned_in_chunks.length > 0}
          <div class="mentions-block">
            <h3>Menciones directas en folios del corpus</h3>
            <div class="mentions-pills">
              {#each sp.mentioned_in_chunks.slice(0, 8) as m}
                <a class="mention-link" href={`/documento/${m.doc_id}#${m.chunk_id}`}>
                  {m.section_title} (f. {m.folio})
                </a>
              {/each}
            </div>
          </div>
        {/if}
      </article>
    {/if}
  </div>
</div>

<style>
  .map-intro {
    margin-bottom: 1rem;
  }

  .intro-top {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 1rem;
    align-items: flex-start;
  }

  .lead {
    margin: 0;
    color: var(--ink-secondary);
    max-width: 72ch;
  }

  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    font-size: 0.84rem;
    font-weight: 600;
    background: var(--bg-subtle);
    padding: 0.5rem 0.8rem;
    border-radius: var(--radius);
    border: 1px solid var(--border);
  }

  .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
  }

  .dot {
    width: 12px;
    height: 12px;
    border-radius: 50%;
    display: inline-block;
  }

  .dot-cabecera {
    background: #7d2e1e;
  }
  .dot-sujeto {
    background: #1d4b4a;
  }
  .dot-informe {
    background: #9a6000;
  }

  .map-filters {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 0.75rem;
    margin-top: 0.9rem;
  }

  .map-workspace {
    display: grid;
    grid-template-columns: minmax(260px, 330px) 1fr;
    gap: 1rem;
    align-items: start;
  }

  @media (max-width: 900px) {
    .map-workspace {
      grid-template-columns: 1fr;
    }
  }

  .places-sidebar h2 {
    font-size: 1.1rem;
    margin-bottom: 0.6rem;
  }

  .places-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
    max-height: 620px;
    overflow-y: auto;
  }

  .place-item {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 0.65rem;
    text-align: left;
    background: var(--bg-page);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 0.5rem 0.65rem;
    cursor: pointer;
    font-family: var(--font-sans);
    color: var(--ink-primary);
  }

  .place-item:hover {
    background: var(--bg-subtle);
  }

  .place-item[aria-current='true'] {
    background: var(--accent-soft);
    border-color: var(--accent);
  }

  .place-order {
    width: 26px;
    height: 26px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 0.78rem;
    font-weight: 700;
    color: #ffffff;
    flex-shrink: 0;
  }

  .place-order.type-cabecera {
    background: #7d2e1e;
  }
  .place-order.type-sujeto {
    background: #1d4b4a;
  }
  .place-order.type-informe {
    background: #9a6000;
  }

  .place-info {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }

  .place-sub {
    font-size: 0.78rem;
    color: var(--ink-muted);
  }

  .map-and-detail {
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .map-frame {
    padding: 0.5rem;
  }

  .map-canvas {
    width: 100%;
    height: 430px;
    border-radius: 4px;
    background: #ebe4d7;
  }

  .map-fallback {
    padding: 0.75rem;
    background: var(--amber-soft);
    border-radius: 4px;
    margin: 0 0 0.5rem;
  }

  .detail-top {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.75rem;
  }

  .badges-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    margin-bottom: 0.4rem;
  }

  .alt-names {
    margin: 0.15rem 0 0;
    font-size: 0.88rem;
    color: var(--ink-secondary);
  }

  .geo-meta {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 0.75rem 1rem;
    margin: 0.9rem 0;
    padding: 0.8rem;
    background: var(--bg-subtle);
    border-radius: var(--radius);
  }

  .geo-meta dt {
    font-size: 0.76rem;
    text-transform: uppercase;
    font-weight: 700;
    color: var(--ink-muted);
  }

  .geo-meta dd {
    margin: 0.15rem 0 0;
    font-size: 0.9rem;
  }

  .precision-note {
    display: block;
    font-size: 0.76rem;
    color: var(--ink-muted);
  }

  .mentions-block h3 {
    font-size: 1rem;
    margin-bottom: 0.45rem;
  }

  .mentions-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }

  .mention-link {
    font-size: 0.82rem;
    padding: 0.25rem 0.6rem;
    background: var(--bg-page);
    border: 1px solid var(--border);
    border-radius: 4px;
    text-decoration: none;
  }

  .mention-link:hover {
    border-color: var(--accent);
  }

  :global(.map-pin) {
    border: 2px solid #ffffff;
    border-radius: 50%;
    color: #ffffff;
    font-weight: 700;
    font-family: var(--font-sans);
    cursor: pointer;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.28);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0;
  }

  :global(.map-pin.pin-cabecera) {
    width: 28px;
    height: 28px;
    font-size: 12px;
    background: #7d2e1e;
  }

  :global(.map-pin.pin-informe) {
    width: 28px;
    height: 28px;
    font-size: 12px;
    background: #9a6000;
  }

  :global(.map-pin.pin-sujeto) {
    width: 18px;
    height: 18px;
    font-size: 12px;
    background: #1d4b4a;
  }

  :global(.map-pin.is-selected) {
    transform: scale(1.22);
    outline: 3px solid #1f1b16;
    z-index: 10;
  }

  :global(.maplibregl-ctrl-attrib a) {
    text-decoration: underline !important;
    color: var(--accent) !important;
  }
</style>
