export interface Env {
  ASSETS: {
    fetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response>;
  };
  AI: {
    run(
      model: string,
      input: { text: string[] }
    ): Promise<{ shape?: number[]; data?: number[][] }>;
  };
}

interface WorkerContext {
  waitUntil(promise: Promise<unknown>): void;
}

const EMBEDDING_MODEL = '@cf/baai/bge-m3';
const MAX_QUERY_LENGTH = 300;

function jsonResponse(body: unknown, status = 200, cacheSeconds = 0): Response {
  const headers = new Headers({
    'Content-Type': 'application/json; charset=utf-8',
  });
  if (cacheSeconds > 0) {
    headers.set('Cache-Control', `public, max-age=${cacheSeconds}`);
  } else {
    headers.set('Cache-Control', 'no-store');
  }
  return new Response(JSON.stringify(body), { status, headers });
}

function l2Normalize(vec: number[]): number[] {
  let sumSq = 0;
  for (let i = 0; i < vec.length; i++) {
    sumSq += vec[i] * vec[i];
  }
  const norm = Math.sqrt(sumSq) || 1;
  return vec.map((v) => v / norm);
}

export default {
  async fetch(request: Request, env: Env, ctx: WorkerContext): Promise<Response> {
    const url = new URL(request.url);

    if (url.pathname === '/api/health') {
      return jsonResponse({ ok: true, model: EMBEDDING_MODEL }, 200, 60);
    }

    if (url.pathname === '/api/embed') {
      if (request.method !== 'POST') {
        return jsonResponse({ error: 'Método no permitido. Usa POST.' }, 405);
      }

      let rawBody: unknown;
      try {
        rawBody = await request.json();
      } catch {
        return jsonResponse({ error: 'Cuerpo JSON inválido.' }, 400);
      }

      const query =
        typeof rawBody === 'object' && rawBody !== null && 'query' in rawBody
          ? String((rawBody as { query: unknown }).query ?? '').trim()
          : '';

      if (!query) {
        return jsonResponse({ error: 'La consulta no puede estar vacía.' }, 400);
      }
      if (query.length > MAX_QUERY_LENGTH) {
        return jsonResponse(
          { error: `La consulta supera el límite de ${MAX_QUERY_LENGTH} caracteres.` },
          400
        );
      }

      // Short edge cache keyed on normalized query
      const cacheKeyUrl = new URL(url.origin + '/__embed_cache');
      cacheKeyUrl.searchParams.set('q', query.toLowerCase());
      const cacheKey = new Request(cacheKeyUrl.toString(), { method: 'GET' });
      const cache = (caches as unknown as { default?: Cache }).default;

      if (cache) {
        const cached = await cache.match(cacheKey);
        if (cached) {
          return cached;
        }
      }

      try {
        const aiResult = await env.AI.run(EMBEDDING_MODEL, { text: [query] });
        const rawVector = aiResult?.data?.[0];
        if (!Array.isArray(rawVector) || rawVector.length !== 1024) {
          return jsonResponse(
            { error: 'Respuesta inesperada del modelo de embeddings.' },
            502
          );
        }

        const vector = l2Normalize(rawVector);
        const resp = jsonResponse(
          {
            model: EMBEDDING_MODEL,
            dims: vector.length,
            vector,
          },
          200,
          300
        );

        if (cache) {
          ctx.waitUntil(cache.put(cacheKey, resp.clone()));
        }
        return resp;
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Error interno en Workers AI';
        return jsonResponse({ error: message }, 502);
      }
    }

    return env.ASSETS.fetch(request);
  },
};
