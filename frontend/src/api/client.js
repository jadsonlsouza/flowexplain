export class ApiClient {
  // This build-time URL is the only deployment configuration exposed to the browser.
  constructor(baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:4000') {
    this.baseUrl = baseUrl.replace(/\/$/, '');
  }

  async listSubjects() {
    const data = await this.request('/api/subjects');
    return data.subjects || [];
  }

  async listExercises(subjectId) {
    const data = await this.request(`/api/subjects/${encodeURIComponent(subjectId)}/exercises`);
    return data.exercises || [];
  }

  async listCatalogExercises({ page = 1, perPage = 20, subjectId } = {}) {
    const parameters = new URLSearchParams({ page: String(page), perPage: String(perPage) });
    if (subjectId) parameters.set('subjectId', subjectId);
    return this.request(`/api/catalog/exercises?${parameters.toString()}`);
  }

  async deleteExercises(exerciseIds) {
    return this.request('/api/exercises', {
      method: 'DELETE',
      body: JSON.stringify({ exerciseIds }),
    });
  }

  async getExercise(exerciseId) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}`);
    return data.exercise;
  }

  async createDraft(payload) {
    const data = await this.request('/api/exercises/drafts', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.exercise;
  }

  async updateDraft(exerciseId, payload) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    return data.exercise;
  }

  async approveExercise(exerciseId) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/approve`, {
      method: 'POST',
    });
    return data.exercise;
  }

  async regenerateRubrics(exerciseId) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/rubrics/regenerate`, {
      method: 'POST',
    });
    return data.exercise;
  }

  async createRubricCandidate(exerciseId) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/rubrics/candidate`, {
      method: 'POST',
    });
    return data.candidate;
  }

  async reviseRubricCandidate(exerciseId, token, failures) {
    const data = await this.request(
      `/api/exercises/${encodeURIComponent(exerciseId)}/rubrics/candidate/${encodeURIComponent(token)}/revise`,
      { method: 'POST', body: JSON.stringify({ failures }) },
    );
    return data.candidate;
  }

  async commitRubricCandidate(exerciseId, token) {
    const data = await this.request(
      `/api/exercises/${encodeURIComponent(exerciseId)}/rubrics/candidate/${encodeURIComponent(token)}/commit`,
      { method: 'POST' },
    );
    return data.exercise;
  }

  async requestHint(exerciseId, payload) {
    return this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/hint`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async requestBlockExplanation(exerciseId, blockId, payload) {
    return this.request(
      `/api/exercises/${encodeURIComponent(exerciseId)}/blocks/${encodeURIComponent(blockId)}/explanation`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    );
  }

  async requestFinalReview(exerciseId, payload) {
    return this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/final-review`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async generateStudentFlow(exerciseId, payload) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/student-flow`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.flow;
  }

  async evaluateNaturalLanguage(exerciseId, answer) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/natural-language-evaluations`, {
      method: 'POST', body: JSON.stringify({ answer }),
    });
    return data.evaluation;
  }

  async importEvaluatorCsv(file) {
    const form = new FormData();
    form.append('file', file);
    return this.requestForm('/api/evaluator/imports', form);
  }

  async importEvaluatorRow(row) {
    return this.request('/api/evaluator/import-row', { method: 'POST', body: JSON.stringify(row) });
  }

  async listEvaluatorExercises() {
    const data = await this.request('/api/evaluator/exercises');
    return data.exercises || [];
  }

  async listEvaluatorBatches() {
    const data = await this.request('/api/evaluator/batches');
    return data.batches || [];
  }

  async createEvaluatorBatch(payload) {
    const data = await this.request('/api/evaluator/batches', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.batch;
  }

  async createRandomEvaluatorBatches(payload) {
    const data = await this.request('/api/evaluator/batches/random', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.batches || [];
  }

  async deleteEvaluatorBatch(batchId) {
    return this.request(`/api/evaluator/batches/${encodeURIComponent(batchId)}`, {
      method: 'DELETE',
    });
  }

  evaluatorBatchExportUrl(batchId) {
    return `${this.baseUrl}/api/evaluator/batches/${encodeURIComponent(batchId)}/export.csv`;
  }

  evaluatorAllBatchesExportUrl() {
    return `${this.baseUrl}/api/evaluator/export.csv`;
  }

  async openEvaluatorSession(payload) {
    return this.request('/api/evaluator/access', { method: 'POST', body: JSON.stringify(payload) });
  }

  async getEvaluatorSession(sessionId) {
    return this.request(`/api/evaluator/sessions/${encodeURIComponent(sessionId)}`);
  }

  async saveEvaluatorOpinion(sessionId, exerciseId, opinion) {
    return this.request(`/api/evaluator/sessions/${encodeURIComponent(sessionId)}/reviews/${encodeURIComponent(exerciseId)}`, {
      method: 'PUT', body: JSON.stringify({ opinion }),
    });
  }

  async saveEvaluatorBlockReview(sessionId, exerciseId, blockId, payload) {
    return this.request(`/api/evaluator/sessions/${encodeURIComponent(sessionId)}/reviews/${encodeURIComponent(exerciseId)}/blocks/${encodeURIComponent(blockId)}`, {
      method: 'PUT', body: JSON.stringify(payload),
    });
  }

  async completeEvaluatorQuestion(sessionId, exerciseId) {
    return this.request(`/api/evaluator/sessions/${encodeURIComponent(sessionId)}/reviews/${encodeURIComponent(exerciseId)}/complete`, { method: 'POST' });
  }

  async requestForm(path, form) {
    const response = await fetch(`${this.baseUrl}${path}`, {
      method: 'POST',
      body: form,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || 'Erro inesperado.');
    }
    return data;
  }

  async request(path, options = {}) {
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || 'Erro inesperado.');
    }
    return data;
  }
}
