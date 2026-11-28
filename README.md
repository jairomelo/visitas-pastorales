# Visitas Pastorales de Oaxaca (1778–1784)

Archivo digital y buscador híbrido sobre las visitas pastorales del obispo **Joseph Gregorio Alonso de Ortigosa** en el obispado de Antequera (Oaxaca y sur de Veracruz), a partir de transcripciones del **Archivo General de Indias (`AGI, México, 2588`)** preparadas por el equipo del INAH.

## Características principales

- **Buscador híbrido (`/`):** combina búsqueda léxica instantánea (`MiniSearch` con diccionario de equivalencias coloniales) y similitud semántica (`@cf/baai/bge-m3` en Cloudflare Workers AI + fusión RRF), con filtros facetados por curato, tipo documental, eje temático e investigador/a, además de degradación silenciosa a modo léxico cuando no hay acceso al endpoint `/api/embed`.
- **Lector paleográfico (`/documento/[slug]`):** 9 documentos segmentados por unidad documental y folio, con conmutador entre **Lectura normalizada** y **Transcripción original**, aislamiento de notas editoriales modernas, pasajes relacionados entre curatos y copia de cita académica.
- **Mapa e itinerario (`/mapa`):** recorrido geohistórico (1778–1784) sobre 19 lugares (8 cabeceras, 10 pueblos sujetos y el informe de Tabaá) con metadatos de **HGIS de las Indias** y **Navarro y Noriega (1963)**, sincronizado con lista lateral navegable por teclado.
- **Directorio prosopográfico (`/actores`):** 38 actores históricos deduplicados con variantes ortográficas y citas verificadas folio por folio.
- **Accesibilidad:** interfaz en español verificada contra **WCAG 2.1 Nivel AA**.

## Arquitectura

- **Pipeline offline (Python + `uv`):** `pipeline/` procesa `sources/transformed/*.md`, `sources/attribution.json` y `data/gazetteer/curatos.geojson` para generar los artefactos estáticos en `public/data/` (`corpus.json`, `actors.json`, `places.geojson`, `questions.json`, `vectors.bin` cuantizado `int8` y `vector-meta.json`).
- **Frontend estático (Astro SSG + Svelte + MapLibre GL):** compilado a `dist/` mediante `output: 'static'`.
- **Worker de borde (`worker/index.ts`):** sirve `./dist` desde `env.ASSETS` y expone `POST /api/embed` usando `env.AI.run("@cf/baai/bge-m3")` y `GET /api/health`.

## Requisitos

- **Python** `>=3.12` y [`uv`](https://docs.astral.sh/uv/)
- **Node.js** `>=20` y `npm`
- **Cloudflare Wrangler** (incluido como dependencia de desarrollo)

## Configuración

1. Copia `.env.example` a `.env` y completa las credenciales necesarias:
   - `CLOUDFLARE_ACCOUNT_ID` y `CLOUDFLARE_API_TOKEN` (para generar embeddings con Workers AI y desplegar).
   - `LLM_BASE_URL` y `LLM_API_KEY` (para el modelo configurado en `config.cfg`: `gemma-4-31b`).
   - `VERIFICATION_BASE_URL` y `VERIFICATION_API_KEY` (para `gemini-3.8-flash`).
   - `WHG_API_KEY` (opcional, para `scripts/gazetteer_query.py`).
2. Revisa `config.cfg` para ajustar identificadores de modelos si es necesario (`EMBEDDING_MODEL`, `LLM_MODEL`, `VERIFICATION_MODEL`).

## Uso local

### 1. Reconstruir el corpus y los índices (opcional; los artefactos ya están en `public/data/`)

```bash
uv sync
uv run python -m pipeline.build
```

Para consultar el World Historical Gazetteer (dataset 14):

```bash
uv run scripts/gazetteer_query.py "San Pablo Huitzo"
```

### 2. Desarrollo y compilación web

```bash
npm install
npm run dev       # Servidor de desarrollo Astro (búsqueda léxica local)
npm run check     # Verificación de tipos Astro / TypeScript
npm run build     # Genera el sitio estático en dist/
```

Para probar el Worker localmente junto con los activos estáticos:

```bash
npx wrangler dev --local
```

### 3. Despliegue en Cloudflare Workers

Asegúrate de tener sesión iniciada con `npx wrangler login` (o un `CLOUDFLARE_API_TOKEN` con permisos de *Workers Scripts: Edit*):

```bash
npm run deploy
```

## Fuentes, atribución y licencia

- **Atribución de transcripciones:** gestionada en `sources/attribution.json` (con respaldo por nombre de archivo y etiqueta `"Transcripción pendiente de atribución"` cuando aún no está asignada).
- **Licencia de las transcripciones y del corpus:** [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/deed.es).
- **Referencia geohistórica:** HGIS de las Indias / World Historical Gazetteer y Fernando Navarro y Noriega (1963), *Catálogo de los curatos y misiones de la Nueva España* (`docs/references.bib`).
