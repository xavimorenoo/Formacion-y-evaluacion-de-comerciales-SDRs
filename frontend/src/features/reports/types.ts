import type { components } from '../../shared/api/schema';

export type Report = components['schemas']['PostCallReport'];
export type ReportTurn = components['schemas']['ReportTurn'];
export type Result = components['schemas']['EvaluationResult'];
export type StatePoint = components['schemas']['StatePoint'];
export type Annotation = components['schemas']['ReportAnnotation'];
export type Selection = { turnId: string; start?: number; end?: number; quote?: string };
export type SelectTurn = (selection: Selection) => void;

export const criterionLabels: Record<string, string> = {
  OPENING: 'Apertura',
  QUESTION_QUALITY: 'Calidad de preguntas',
  REFORMULATION: 'Reformulación',
  DEPTH: 'Profundidad',
  LISTENING: 'Escucha',
  OBJECTION_HANDLING: 'Gestión de objeciones',
  PAIN_FORMULATION: 'Formulación del dolor',
};
export const painLabels = {
  SDR: 'Formulado por ti',
  PROSPECT: 'Expresado por el prospecto',
  SHARED_AMBIGUOUS: 'Compartido / atribución ambigua',
};
export const lossLabels = {
  BAD_OPENER: 'Apertura fallida',
  NO_INTEREST: 'Sin interés',
  EMAIL_BRUSH_OFF: 'Derivación a email',
  EXISTING_PROVIDER: 'Proveedor existente',
  TRUST_LOST: 'Pérdida de confianza',
  TIME_EXPIRED: 'Tiempo agotado',
  HANG_UP: 'El prospecto colgó',
  NO_SHOW_MEETING: 'Reunión sin compromiso',
  OTHER: 'Otro motivo',
};
export const semanticLabels: Record<string, string> = {
  PENDING: 'Pendiente',
  NO_TRANSCRIPT: 'Sin conversación para evaluar',
  SKIPPED_INPUT_LIMIT: 'Conversación fuera del límite de evaluación semántica',
  FAKE_NOT_ASSESSED: 'Modo de prueba: sin evaluación semántica',
  ASSESSED: 'Evaluación con evidencias',
  PARTIAL: 'Evaluación parcial con evidencias',
  NO_EVIDENCE: 'Sin evidencias suficientes',
};
export function score(value: number | null | undefined) {
  return value == null
    ? 'N/A'
    : new Intl.NumberFormat('es-ES', { maximumFractionDigits: 1 }).format(value);
}
export function time(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

export function citationSelection(citation: components['schemas']['Citation']): Selection {
  return {
    turnId: citation.turn_id,
    start: citation.start,
    end: citation.end,
    quote: citation.quote,
  };
}

export function highlightParts(text: string, selection: Selection | null) {
  // API offsets count Unicode code points, whereas JavaScript strings use UTF-16.
  const points = Array.from(text);
  const { start, end, quote } = selection ?? {};
  if (
    start == null ||
    end == null ||
    start < 0 ||
    end <= start ||
    end > points.length ||
    points.slice(start, end).join('') !== quote
  )
    return { before: text, match: '', after: '' };
  return {
    before: points.slice(0, start).join(''),
    match: points.slice(start, end).join(''),
    after: points.slice(end).join(''),
  };
}
