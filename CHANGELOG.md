# Changelog

Todos los cambios notables de este proyecto se documentarán en este archivo siguiendo [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Unreleased]

### Added
- Sección lateral **Lugares mencionados (n)** en `/documento/[slug]` con enlaces al mapa (`/mapa?curato=...`) y saltos directos por folio (`#chunk_id`) dentro del documento.

### Fixed
- Coincidencia por límites de palabra en `pipeline/02_extract_entities.py` (`build_places_geojson`) para evitar falsos positivos de subcadena (p. ej. `Oteapan` dentro de `Soteapan`).
- Scroll independiente y altura acotada al viewport en `.reader-sidebar` de `DocumentReader.svelte` para consultar **Actores** y **Lugares mencionados** sin depender del desplazamiento del cuerpo documental.

## [0.1.0-pre-alpha] - 2026-11-27

### Added
- Pipeline offline en Python (`uv`) para segmentar los 7 archivos fuente en 9 documentos lógicos (97 pasajes), generar doble capa textual (`verbatim_text` / `normalized_text`), aislar notas editoriales modernas y resolver atribución bajo licencia CC BY-NC 4.0.
- Extracción y verificación prosopográfica de 38 actores históricos y 58 citas textuales verificadas contra las transcripciones originales (`public/data/actors.json`).
- Enriquecimiento geohistórico de `data/gazetteer/curatos.geojson` y `public/data/places.geojson` con 19 lugares (8 cabeceras, 10 pueblos sujetos y 1 informe) usando World Historical Gazetteer (`scripts/gazetteer_query.py`), HGIS de las Indias y Navarro y Noriega (1963).
- Índice semántico cuantizado `int8` (`@cf/baai/bge-m3` en `public/data/vectors.bin` y `vector-meta.json`) y 10 preguntas analíticas de muestra (`public/data/questions.json`).
- Aplicación estática en Astro + islas Svelte en español con buscador híbrido (`MiniSearch` + RRF y degradación léxica), lector documental por folio con copia de cita académica, mapa de itinerario accesible por teclado (MapLibre GL), directorio de actores y página de fuentes.
- Worker de Cloudflare (`worker/index.ts`, `wrangler.jsonc`) con `POST /api/embed`, `GET /api/health` y servicio de activos estáticos desde `env.ASSETS`.
- `README.md` con guía de configuración, pipeline y despliegue.
