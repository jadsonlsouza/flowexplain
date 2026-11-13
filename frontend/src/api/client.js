export class ApiClient {
  // This build-time URL is the only deployment configuration exposed to the browser.
  constructor(baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:4000') {
    this.baseUrl = baseUrl.replace(/\/$/, '');
    this.authoringAdminKey = '';
    this.authoringStudyAccessCode = '';
  }

  setAuthoringAdminKey(key) {
    this.authoringAdminKey = String(key || '').trim();
  }

  authoringAdminHeaders() {
    if (!this.authoringAdminKey) {
      throw new Error('Informe a chave administrativa dos estudos de autoria.');
    }
    return { 'X-Authoring-Admin-Key': this.authoringAdminKey };
  }

  authoringAdminRequest(path, options = {}) {
    return this.request(path, {
      ...options,
      headers: {
        ...this.authoringAdminHeaders(),
        ...(options.headers || {}),
      },
    });
  }

  setAuthoringStudyAccessCode(accessCode) {
    this.authoringStudyAccessCode = String(accessCode || '').trim().toUpperCase();
  }

  authoringStudyHeaders(accessCode = this.authoringStudyAccessCode) {
    const normalizedAccessCode = String(accessCode || '').trim().toUpperCase();
    if (!normalizedAccessCode) {
      throw new Error('Informe o código de acesso ao estudo.');
    }
    return { 'X-Authoring-Access-Code': normalizedAccessCode };
  }

  authoringStudyRequest(path, options = {}) {
    return this.request(path, {
      ...options,
      headers: {
        ...this.authoringStudyHeaders(),
        ...(options.headers || {}),
      },
    });
  }

  async listSubjects() {
    const data = await this.request('/api/subjects');
    return data.subjects || [];
  }

  async listExercises(subjectId) {
    const data = await this.request(`/api/subjects/${encodeURIComponent(subjectId)}/exercises`);
    return data.exercises || [];
  }

  async listCatalogExercises({ page = 1, perPage = 20, subjectId, language } = {}) {
    const parameters = new URLSearchParams({ page: String(page), perPage: String(perPage) });
    if (subjectId) parameters.set('subjectId', subjectId);
    if (language) parameters.set('language', language);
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

  async listAuthoringStudyExercises() {
    const data = await this.authoringAdminRequest('/api/authoring-studies/exercises');
    return data.exercises || [];
  }

  async listAuthoringStudies() {
    const data = await this.authoringAdminRequest('/api/authoring-studies');
    return data.studies || [];
  }

  createAuthoringStudy(payload) {
    return this.authoringAdminRequest('/api/authoring-studies', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  createRandomAuthoringStudy(payload) {
    return this.authoringAdminRequest('/api/authoring-studies/random', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  deleteAuthoringStudy(studyId) {
    return this.authoringAdminRequest(`/api/authoring-studies/${encodeURIComponent(studyId)}`, {
      method: 'DELETE',
    });
  }

  async listAuthoringStudyResults(studyId) {
    const data = await this.authoringAdminRequest(`/api/authoring-studies/${encodeURIComponent(studyId)}/results`);
    return data.results || [];
  }

  async getAuthoringStudySubmission(submissionId) {
    const data = await this.authoringAdminRequest(`/api/authoring-studies/submissions/${encodeURIComponent(submissionId)}`);
    return data.submission;
  }

  async saveAuthoringStudyReview(submissionId, payload) {
    const data = await this.authoringAdminRequest(
      `/api/authoring-studies/submissions/${encodeURIComponent(submissionId)}/review`,
      { method: 'PUT', body: JSON.stringify(payload) },
    );
    return data;
  }

  async fetchAuthoringStudyExport(studyId = '') {
    const path = studyId
      ? `/api/authoring-studies/${encodeURIComponent(studyId)}/export`
      : '/api/authoring-studies/export';
    const response = await fetch(`${this.baseUrl}${path}`, {
      headers: this.authoringAdminHeaders(),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.error || 'Não foi possível baixar o CSV.');
    }
    const disposition = response.headers?.get?.('content-disposition') || '';
    const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] || 'estudos-de-autoria.csv';
    return { blob: await response.blob(), filename };
  }

  async openAuthoringStudySession(payload) {
    const accessCode = String(payload?.accessCode || '').trim().toUpperCase();
    this.setAuthoringStudyAccessCode(accessCode);
    return this.request('/api/authoring-studies/access', {
      method: 'POST',
      headers: this.authoringStudyHeaders(accessCode),
      body: JSON.stringify({ ...payload, accessCode }),
    });
  }

  async getAuthoringStudySession(sessionId) {
    return this.authoringStudyRequest(`/api/authoring-studies/sessions/${encodeURIComponent(sessionId)}`);
  }

  async startAuthoringStudySubmission(sessionId, studyExerciseId) {
    const data = await this.authoringStudyRequest(
      `/api/authoring-studies/sessions/${encodeURIComponent(sessionId)}/questions/${encodeURIComponent(studyExerciseId)}/start`,
      { method: 'POST' },
    );
    return data.submission;
  }

  async saveAuthoringStudySubmissionDraft(sessionId, studyExerciseId, graph) {
    const data = await this.authoringStudyRequest(
      `/api/authoring-studies/sessions/${encodeURIComponent(sessionId)}/questions/${encodeURIComponent(studyExerciseId)}/draft`,
      { method: 'PUT', body: JSON.stringify({ graph }) },
    );
    return data.submission;
  }

  async completeAuthoringStudySubmission(sessionId, studyExerciseId, graph) {
    const data = await this.authoringStudyRequest(
      `/api/authoring-studies/sessions/${encodeURIComponent(sessionId)}/questions/${encodeURIComponent(studyExerciseId)}/complete`,
      { method: 'POST', body: JSON.stringify({ graph }) },
    );
    return data.submission;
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
