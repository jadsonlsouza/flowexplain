import { beforeEach, describe, expect, it } from 'vitest';
import { createLocale } from '../lib/locale.js';

describe('interface language', () => {
  beforeEach(() => localStorage.clear());

  it('defaults to Portuguese and persists the selected language', () => {
    const locale = createLocale(localStorage);
    expect(locale.language.value).toBe('pt');
    locale.setLanguage('en');
    expect(createLocale(localStorage).language.value).toBe('en');
  });

  it('translates interface strings and leaves unknown content unchanged', () => {
    const locale = createLocale(localStorage);
    expect(locale.t('Catálogo')).toBe('Catálogo');
    locale.setLanguage('en');
    expect(locale.t('Catálogo')).toBe('Catalog');
    expect(locale.t('Enunciado cadastrado pelo professor')).toBe('Enunciado cadastrado pelo professor');
  });

  it('translates the exercise controls without translating question text', () => {
    const locale = createLocale(localStorage);
    locale.setLanguage('en');
    expect(locale.t('Enunciado')).toBe('Problem statement');
    expect(locale.t('Código Python')).toBe('Python code');
    expect(locale.t('Verificar solução')).toBe('Check solution');
    expect(locale.t('Leia números e some os pares.')).toBe('Leia números e some os pares.');
  });
});
