import type { components } from '../../shared/api/schema';

export type Dashboard = components['schemas']['SdrDashboard'];
export type Performance = components['schemas']['PerformanceSeries'];
export type Filters = {
  from: string;
  to: string;
  scenario: string;
  assistance: components['schemas']['AssistanceFilter'];
  page: number;
};

export function readFilters(search: URLSearchParams, now = new Date()): Filters {
  const past = new Date(now);
  past.setUTCDate(past.getUTCDate() - 89);
  const assistance = search.get('assistance');
  const page = Number(search.get('page') ?? 1);
  return {
    from: search.get('from') ?? past.toISOString().slice(0, 10),
    to: search.get('to') ?? now.toISOString().slice(0, 10),
    scenario: search.get('scenario') ?? '',
    assistance: assistance === 'ASSISTED' || assistance === 'UNASSISTED' ? assistance : 'ALL',
    page: Number.isSafeInteger(page) && page > 0 && page <= 10000 ? page : 1,
  };
}

export function filterQuery(filters: Filters): string {
  const end = new Date(`${filters.to}T00:00:00Z`);
  if (!Number.isFinite(end.getTime())) throw new Error('La fecha final no es válida.');
  end.setUTCDate(end.getUTCDate() + 1);
  const query = new URLSearchParams({
    since: `${filters.from}T00:00:00Z`,
    until: end.toISOString(),
    assistance: filters.assistance,
    page: String(filters.page),
  });
  if (filters.scenario) query.set('scenario_id', filters.scenario);
  return query.toString();
}

export const evaluationLabels: Record<string, string> = {
  NOT_REQUESTED: 'Informe por preparar',
  PENDING: 'Evaluación pendiente',
  RUNNING: 'Evaluando',
  FAILED: 'Evaluación fallida',
  INVALID: 'Evaluación incompatible',
  COMPLETED: 'Evaluada',
};

export function date(value: string) {
  return new Intl.DateTimeFormat('es-ES', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(value));
}
