import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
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

  it('throws backend error messages', async () => {
    global.fetch = vi.fn(async () => ({
      ok: false,
      json: async () => ({ error: 'Falha controlada' }),
    }));
    const client = new ApiClient('http://localhost:4000');

    await expect(client.listSubjects()).rejects.toThrow('Falha controlada');
  });
});
