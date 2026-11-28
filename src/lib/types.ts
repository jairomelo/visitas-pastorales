export interface ActorRef {
  actor_id: string;
  canonical_name: string;
  rol: string;
}

export interface CorpusChunk {
  chunk_id: string;
  doc_id: string;
  order: number;
  section_title: string;
  section_type: 'encabezado' | 'providencia' | 'capitulo' | 'anexo' | 'certificacion';
  folio_start: string;
  folio_end: string;
  folio_label: string;
  verbatim_text: string;
  normalized_text: string;
  editorial_notes: string[];
  thematic_tags: string[];
  actors: ActorRef[];
  places: string[];
}

export interface CorpusDocument {
  doc_id: string;
  slug: string;
  title: string;
  curato: string;
  curato_display: string;
  doc_type: 'auto_visita' | 'informe';
  date: string;
  date_display: string;
  year: number;
  itinerary_order: number;
  transcription_type: 'paleografica' | 'modernizada' | 'resumen_anotado';
  archive_ref: string;
  source_file: string;
  license: string;
  researcher: string;
  attribution_source: string;
  attributed: boolean;
  editorial_notes: string[];
  thematic_tags: string[];
  actor_count: number;
  chunks: CorpusChunk[];
}

export interface CorpusData {
  thematic_tags: Record<string, string>;
  documents: CorpusDocument[];
}

export interface ActorMention {
  doc_id: string;
  doc_title: string;
  curato: string;
  year: number;
  chunk_id: string;
  folio: string;
  section_title: string;
  rol: string;
  cita_textual: string;
}

export interface ActorRecord {
  actor_id: string;
  canonical_name: string;
  variants: string[];
  primary_role: string;
  tipo_clero: 'secular' | 'regular' | 'laico' | 'autoridad_civil' | 'desconocido';
  grado_academico: string | null;
  bio_note: string;
  mention_count: number;
  doc_ids: string[];
  mentions: ActorMention[];
}

export interface ActorsData {
  actors: ActorRecord[];
}

export interface RelatedPassage {
  chunk_id: string;
  doc_id: string;
  curato: string;
  curato_display: string;
  year: number;
  section_title: string;
  folio_label: string;
  score: number;
}

export interface VectorMeta {
  model: string;
  dims: number;
  count: number;
  quantization: string;
  chunks: Array<{
    chunk_id: string;
    doc_id: string;
    scale: number;
  }>;
  related: Record<string, RelatedPassage[]>;
}

export interface QuestionItem {
  id: string;
  question: string;
  author_focus: string;
  thematic_tag: string;
  query: string;
  top_chunks: Array<{
    chunk_id: string;
    doc_id: string;
    curato: string;
    year: number;
    folio_label: string;
    score: number;
  }>;
}

export interface PlaceFeatureProperties {
  place_id: string;
  curato: string;
  obispado: string;
  partido: string;
  intendencia: string;
  alternate_names: string[];
  gazetteer: string;
  gazetteer_uri: string;
  whg_id?: string;
  place_type: 'cabecera' | 'sujeto' | 'informe';
  parent_curato: string | null;
  coord_precision: 'hgis' | 'referencia_bibliografica' | 'aproximada';
  doc_id: string | null;
  doc_title: string | null;
  visit_date: string | null;
  visit_date_display: string | null;
  year: number | null;
  itinerary_order: number;
  chunk_count: number;
  actor_count: number;
  mentioned_in_chunks: Array<{
    doc_id: string;
    chunk_id: string;
    folio: string;
    section_title: string;
  }>;
}

export interface PlaceFeature {
  type: 'Feature';
  geometry: {
    type: 'Point';
    coordinates: [number, number];
  };
  properties: PlaceFeatureProperties;
}

export interface PlacesGeoJSON {
  type: 'FeatureCollection';
  features: PlaceFeature[];
}

export interface DocumentPlaceMention {
  place_id: string;
  curato: string;
  place_type: 'cabecera' | 'sujeto' | 'informe';
  partido: string;
  intendencia: string;
  mentions: Array<{
    chunk_id: string;
    folio: string;
    section_title: string;
  }>;
}
