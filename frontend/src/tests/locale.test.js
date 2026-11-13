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
});
