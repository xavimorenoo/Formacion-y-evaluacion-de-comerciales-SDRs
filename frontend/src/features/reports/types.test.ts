import { describe, expect, it } from 'vitest';
import { highlightParts } from './types';

describe('Exact citations in confirmed transcript', () => {
  it('uses Python Unicode offsets including emoji before and inside the quote', () => {
    const text = '😀 Inicio: ¿cómo va 🚀? fin';
    const quote = '¿cómo va 🚀?';
    expect(highlightParts(text, { turnId: 'turn', start: 10, end: 21, quote })).toEqual({
      before: '😀 Inicio: ',
      match: quote,
      after: ' fin',
    });
  });
  it('does not highlight a mismatched or out-of-bounds quote', () => {
    for (const selection of [
      { turnId: 'turn', start: 0, end: 100, quote: 'text' },
      { turnId: 'turn', start: 0, end: 4, quote: 'fake' },
    ]) {
      expect(highlightParts('text', selection).match).toBe('');
    }
  });
});
