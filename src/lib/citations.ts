import type { CorpusChunk, CorpusDocument } from './types';

export interface TextSegment {
  text: string;
  highlight: boolean;
}

export function buildAcademicCitation(
  doc: CorpusDocument,
  chunk?: CorpusChunk,
  originUrl = 'https://visitas.jairomelo.workers.dev'
): string {
  const folioPart =
    chunk && chunk.folio_label && chunk.folio_label !== 's/f'
      ? `, f. ${chunk.folio_label}`
      : '';
  const sectionPart = chunk ? `, ${chunk.section_title}` : '';
  const attributionPart = doc.attributed
    ? `Transcripción de ${doc.researcher}`
    : doc.researcher;
  const targetUrl = chunk
    ? `${originUrl}/documento/${doc.slug}#${chunk.chunk_id}`
    : `${originUrl}/documento/${doc.slug}`;

  return `Archivo General de Indias (AGI), México, 2588. "${doc.title}" (${doc.date_display})${folioPart}${sectionPart}. ${attributionPart}. En Corpus Visitas Pastorales de Oaxaca (siglo XVIII), INAH, licencia ${doc.license}. Disponible en: ${targetUrl}`;
}

export function stripDiacritics(input: string): string {
  return input.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

export function extractSnippetSegments(
  text: string,
  terms: string[],
  maxLength = 260
): TextSegment[] {
  const cleanTerms = terms
    .map((t) => stripDiacritics(t.trim().toLowerCase()))
    .filter((t) => t.length >= 2);

  if (!text) return [{ text: '', highlight: false }];
  if (cleanTerms.length === 0) {
    const clipped = text.length > maxLength ? text.slice(0, maxLength).trimEnd() + '…' : text;
    return [{ text: clipped, highlight: false }];
  }

  const normText = stripDiacritics(text).toLowerCase();
  let bestPos = -1;
  for (const term of cleanTerms) {
    const pos = normText.indexOf(term);
    if (pos !== -1 && (bestPos === -1 || pos < bestPos)) {
      bestPos = pos;
    }
  }

  let start = 0;
  let end = Math.min(text.length, maxLength);
  if (bestPos !== -1) {
    start = Math.max(0, bestPos - Math.floor(maxLength * 0.3));
    end = Math.min(text.length, start + maxLength);
    if (start > 0) {
      const nextSpace = text.indexOf(' ', start);
      if (nextSpace !== -1 && nextSpace < bestPos) {
        start = nextSpace + 1;
      }
    }
  }

  let slice = text.slice(start, end).trim();
  if (start > 0) slice = '…' + slice;
  if (end < text.length) slice = slice + '…';

  // Build non-overlapping highlight segments safely without HTML injection
  const normSlice = stripDiacritics(slice).toLowerCase();
  const ranges: Array<[number, number]> = [];
  for (const term of cleanTerms) {
    let idx = 0;
    while (idx < normSlice.length) {
      const found = normSlice.indexOf(term, idx);
      if (found === -1) break;
      ranges.push([found, found + term.length]);
      idx = found + term.length;
    }
  }

  if (ranges.length === 0) {
    return [{ text: slice, highlight: false }];
  }

  ranges.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  const merged: Array<[number, number]> = [];
  for (const [s, e] of ranges) {
    const prev = merged[merged.length - 1];
    if (prev && s <= prev[1]) {
      prev[1] = Math.max(prev[1], e);
    } else {
      merged.push([s, e]);
    }
  }

  const segments: TextSegment[] = [];
  let cursor = 0;
  for (const [s, e] of merged) {
    if (s > cursor) {
      segments.push({ text: slice.slice(cursor, s), highlight: false });
    }
    segments.push({ text: slice.slice(s, e), highlight: true });
    cursor = e;
  }
  if (cursor < slice.length) {
    segments.push({ text: slice.slice(cursor), highlight: false });
  }
  return segments;
}

export const DOC_TYPE_LABELS: Record<string, string> = {
  auto_visita: 'Auto de visita',
  informe: 'Informe parroquial',
};

export const TRANSCRIPTION_TYPE_LABELS: Record<string, string> = {
  paleografica: 'Transcripción paleográfica',
  modernizada: 'Transcripción modernizada',
  resumen_anotado: 'Resumen anotado',
};

export const CLERO_LABELS: Record<string, string> = {
  secular: 'Clero secular',
  regular: 'Clero regular',
  laico: 'Laico / Feligrés / Mayordomo',
  autoridad_civil: 'Autoridad civil / Justicia',
  desconocido: 'Sin especificar',
};
