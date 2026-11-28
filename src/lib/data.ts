import fs from 'node:fs';
import path from 'node:path';
import type { ActorsData, CorpusData, PlacesGeoJSON, QuestionItem, VectorMeta } from './types';

const DATA_DIR = path.resolve(process.cwd(), 'public', 'data');

export function loadCorpus(): CorpusData {
  const raw = fs.readFileSync(path.join(DATA_DIR, 'corpus.json'), 'utf-8');
  return JSON.parse(raw) as CorpusData;
}

export function loadActors(): ActorsData {
  const raw = fs.readFileSync(path.join(DATA_DIR, 'actors.json'), 'utf-8');
  return JSON.parse(raw) as ActorsData;
}

export function loadPlaces(): PlacesGeoJSON {
  const raw = fs.readFileSync(path.join(DATA_DIR, 'places.geojson'), 'utf-8');
  return JSON.parse(raw) as PlacesGeoJSON;
}

export function loadVectorMeta(): VectorMeta {
  const raw = fs.readFileSync(path.join(DATA_DIR, 'vector-meta.json'), 'utf-8');
  return JSON.parse(raw) as VectorMeta;
}

export function loadQuestions(): QuestionItem[] {
  const raw = fs.readFileSync(path.join(DATA_DIR, 'questions.json'), 'utf-8');
  return (JSON.parse(raw) as { questions: QuestionItem[] }).questions;
}
