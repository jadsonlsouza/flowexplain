import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { ApiClient } from '../api/client.js';

describe('ApiClient', () => {
  beforeEach(() => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({ subjects: [{ id: 's1', name: 'Laços' }] }),
    }));
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('loads subjects from the backend', async () => {
    const client = new ApiClient('http://localhost:4000');

    const subjects = await client.listSubjects();

    expect(subjects).toEqual([{ id: 's1', name: 'Laços' }]);
    expect(fetch).toHaveBeenCalledWith('http://localhost:4000/api/subjects', expect.objectContaining({ headers: expect.any(Object) }));
  });

  it('loads paginated catalog entries and deletes selected exercises', async () => {
    global.fetch = vi.fn(async (url) => ({
      ok: true,
      json: async () => (String(url).includes('/catalog/')
        ? { exercises: [{ id: 'e1' }], page: 2, total: 21, totalPages: 2 }
        : { deletedExerciseIds: ['e1'] }),
    }));
    const client = new ApiClient('http://localhost:4000');

    await expect(client.listCatalogExercises({ page: 2, subjectId: 'subject 1' })).resolves.toMatchObject({
      page: 2,
      total: 21,
    });
    await expect(client.deleteExercises(['e1'])).resolves.toEqual({ deletedExerciseIds: ['e1'] });

    expect(fetch).toHaveBeenNthCalledWith(
      1,
      'http://localhost:4000/api/catalog/exercises?page=2&perPage=20&subjectId=subject+1',
      expect.any(Object),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      2,
      'http://localhost:4000/api/exercises',
      expect.objectContaining({ method: 'DELETE', body: JSON.stringify({ exerciseIds: ['e1'] }) }),
    );
  });

  it('uses the Cloud Run URL supplied at build time', () => {
    const client = new ApiClient('https://fluxograma-api-abc-uc.a.run.app/');

    expect(client.baseUrl).toBe('https://fluxograma-api-abc-uc.a.run.app');
  });

  it('does not contain a Supabase URL or service key configuration', () => {
    const source = readFileSync(resolve(process.cwd(), 'src/api/client.js'), 'utf8');

    expect(source).not.toContain('SUPABASE_SERVICE_ROLE');
    expect(source).not.toContain('createClient(');
  });

  it('throws backend error messages', async () => {
    global.fetch = vi.fn(async () => ({
      ok: false,
      json: async () => ({ error: 'Falha controlada' }),
    }));
    const client = new ApiClient('http://localhost:4000');

    await expect(client.listSubjects()).rejects.toThrow('Falha controlada');
  });

  it('requests an abstract student flow for the current code', async () => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({ flow: { nodes: [{ id: 'S1' }] } }),
    }));
    const client = new ApiClient('http://localhost:4000');

    const flow = await client.generateStudentFlow('e 1', { studentCode: 'print(1)' });

    expect(flow).toEqual({ nodes: [{ id: 'S1' }] });
    expect(fetch).toHaveBeenCalledWith(
      'http://localhost:4000/api/exercises/e%201/student-flow',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ studentCode: 'print(1)' }) }),
    );
  });

  it('regenerates rubrics for an exercise', async () => {
    const exercise = { id: 'e 1', blocks: [] };
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({ exercise }),
    }));
    const client = new ApiClient('http://localhost:4000');

    const updated = await client.regenerateRubrics('e 1');

    expect(updated).toEqual(exercise);
    expect(fetch).toHaveBeenCalledWith(
      'http://localhost:4000/api/exercises/e%201/rubrics/regenerate',
      expect.objectContaining({ method: 'POST' }),
    );
  });

  it('creates, revises, and commits rubric candidates', async () => {
    const candidate = { token: 'token-1', blocks: [] };
    global.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ candidate }) }));
    const client = new ApiClient('http://localhost:4000');

    await client.createRubricCandidate('e 1');
    await client.reviseRubricCandidate('e 1', 'token-1', [{ id: 'loop', label: 'Loop', reason: 'missing' }]);

    expect(fetch).toHaveBeenNthCalledWith(
      2,
      'http://localhost:4000/api/exercises/e%201/rubrics/candidate/token-1/revise',
      expect.objectContaining({ body: JSON.stringify({ failures: [{ id: 'loop', label: 'Loop', reason: 'missing' }] }) }),
    );
  });

  it('requests a contextual explanation for the selected block', async () => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({ explanation: 'Revise a leitura da entrada.' }),
    }));
    const client = new ApiClient('http://localhost:4000');

    const response = await client.requestBlockExplanation('e 1', 'read/input', {
      studentCode: 'nota = input()',
      blockState: 'partial',
    });

    expect(response).toEqual({ explanation: 'Revise a leitura da entrada.' });
    expect(fetch).toHaveBeenCalledWith(
      'http://localhost:4000/api/exercises/e%201/blocks/read%2Finput/explanation',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ studentCode: 'nota = input()', blockState: 'partial' }),
      }),
    );
  });

  it('uses evaluator administration endpoints', async () => {
    const file = new File(['enunciado,codigo\nTeste,print(1)'], 'questoes.csv', { type: 'text/csv' });
    global.fetch = vi.fn(async (url) => ({
      ok: true,
      json: async () => {
        if (String(url).endsWith('/imports')) return { created: 1, rows: [] };
        if (String(url).endsWith('/exercises')) return { exercises: [{ id: 'e1' }] };
        return { batch: { id: 'b1', accessCode: 'FLOW-123' } };
      },
    }));
    const client = new ApiClient('http://localhost:4000');

    await expect(client.importEvaluatorCsv(file)).resolves.toEqual({ created: 1, rows: [] });
    await expect(client.listEvaluatorExercises()).resolves.toEqual([{ id: 'e1' }]);
    await expect(client.createEvaluatorBatch({ name: 'Grupo A', exerciseIds: ['e1'] })).resolves.toEqual({ id: 'b1', accessCode: 'FLOW-123' });

    expect(fetch).toHaveBeenNthCalledWith(
      1,
      'http://localhost:4000/api/evaluator/imports',
      expect.objectContaining({ method: 'POST', body: expect.any(FormData) }),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      3,
      'http://localhost:4000/api/evaluator/batches',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ name: 'Grupo A', exerciseIds: ['e1'] }) }),
    );
  });

  it('creates random evaluator batches in one request', async () => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({ batches: [{ id: 'b1' }, { id: 'b2' }] }),
    }));
    const client = new ApiClient('http://localhost:4000');

    await expect(client.createRandomEvaluatorBatches({
      name: 'Piloto', reviewerCount: 2, questionsPerReviewer: 3,
    })).resolves.toEqual([{ id: 'b1' }, { id: 'b2' }]);

    expect(fetch).toHaveBeenCalledWith(
      'http://localhost:4000/api/evaluator/batches/random',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ name: 'Piloto', reviewerCount: 2, questionsPerReviewer: 3 }),
      }),
    );
  });

  it('deletes an evaluator batch', async () => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({ deletedBatchId: 'batch 1' }),
    }));
    const client = new ApiClient('http://localhost:4000');

    await expect(client.deleteEvaluatorBatch('batch 1')).resolves.toEqual({ deletedBatchId: 'batch 1' });

    expect(fetch).toHaveBeenCalledWith(
      'http://localhost:4000/api/evaluator/batches/batch%201',
      expect.objectContaining({ method: 'DELETE' }),
    );
  });

  it('uses the runtime-only authoring administrator key for protected study requests', async () => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({
        exercises: [{ id: 'exercise-1' }],
        study: { id: 'study-1', name: 'Autoria piloto' },
        batches: [{ id: 'batch-1', accessCode: 'AUTHOR-1' }],
      }),
    }));
    const client = new ApiClient('http://localhost:4000');
    client.setAuthoringAdminKey(' admin-only-key ');

    await expect(client.listAuthoringStudyExercises()).resolves.toEqual([{ id: 'exercise-1' }]);
    await expect(client.createAuthoringStudy({ name: 'Autoria piloto', exerciseIds: ['exercise-1'] })).resolves.toMatchObject({
      study: { id: 'study-1' },
    });
    await expect(client.createRandomAuthoringStudy({
      name: 'Autoria piloto', professorCount: 2, questionsPerProfessor: 3,
    })).resolves.toMatchObject({ batches: [{ id: 'batch-1' }] });

    expect(fetch).toHaveBeenNthCalledWith(
      1,
      'http://localhost:4000/api/authoring-studies/exercises',
      expect.objectContaining({ headers: expect.objectContaining({ 'X-Authoring-Admin-Key': 'admin-only-key' }) }),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      2,
      'http://localhost:4000/api/authoring-studies',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ name: 'Autoria piloto', exerciseIds: ['exercise-1'] }),
      }),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      3,
      'http://localhost:4000/api/authoring-studies/random',
      expect.objectContaining({ method: 'POST' }),
    );
  });

  it('downloads authoring study CSV through an authenticated request instead of exposing the key in a URL', async () => {
    const blob = new Blob(['studyName'], { type: 'text/csv' });
    global.fetch = vi.fn(async () => ({
      ok: true,
      blob: async () => blob,
      headers: { get: () => 'attachment; filename="autoria.csv"' },
    }));
    const client = new ApiClient('http://localhost:4000');
    client.setAuthoringAdminKey('admin-key');

    await expect(client.fetchAuthoringStudyExport('study 1')).resolves.toEqual({
      blob,
      filename: 'autoria.csv',
    });

    expect(fetch).toHaveBeenCalledWith(
      'http://localhost:4000/api/authoring-studies/study%201/export',
      expect.objectContaining({ headers: expect.objectContaining({ 'X-Authoring-Admin-Key': 'admin-key' }) }),
    );
  });

  it('uses the authoring access code header for every public study session request', async () => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({
        session: { id: 'session-1' },
        progress: { questions: [] },
        submission: { id: 'submission-1', status: 'draft', graph: { nodes: [], edges: [] } },
      }),
    }));
    const client = new ApiClient('http://localhost:4000');
    client.setAuthoringStudyAccessCode(' author-123 ');

    await client.getAuthoringStudySession('session 1');
    await client.startAuthoringStudySubmission('session 1', 'question 1');
    await client.saveAuthoringStudySubmissionDraft('session 1', 'question 1', { nodes: [], edges: [] });
    await client.completeAuthoringStudySubmission('session 1', 'question 1', { nodes: [{ id: 'n1' }], edges: [] });

    for (const [, options] of fetch.mock.calls) {
      expect(options.headers).toMatchObject({ 'X-Authoring-Access-Code': 'AUTHOR-123' });
    }
  });
});
