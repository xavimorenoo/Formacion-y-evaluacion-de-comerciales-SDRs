import type { components } from '../../shared/api/schema';

export type TrainingCatalog = components['schemas']['TrainingCatalogResponse'];
export type PracticeSummary = components['schemas']['PracticeSummaryResponse'];
export type Briefing = components['schemas']['BriefingResponse'];
export type SimulationSession = components['schemas']['SimulationSessionResponse'];
export type SimulationTurn = components['schemas']['SimulationTurnResponse'];
export type CoachMode = components['schemas']['CoachMode'];
export type CoachingRequest = components['schemas']['CoachingRequest'];
export type Difficulty = components['schemas']['DifficultyPreset'];
export type Outcome = components['schemas']['Outcome'];

export function trainingInitials(name: string): string {
  return (
    name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0] ?? '')
      .join('')
      .toLocaleUpperCase('es') || 'P'
  );
}

export const difficultyLabels: Record<Difficulty, string> = {
  EASY: 'Fácil',
  MEDIUM: 'Intermedia',
  HARD: 'Difícil',
  CUSTOM: 'Personalizada',
};

export const outcomeLabels: Record<Outcome, string> = {
  MEETING_BOOKED: 'Reunión conseguida',
  QUALIFIED_MEETING_BOOKED: 'Reunión cualificada conseguida',
  LOST: 'Llamada perdida',
  INCOMPLETE: 'Práctica finalizada',
};

export function durationLabel(seconds: number | null): string {
  if (seconds === null) return 'Sin límite';
  const minutes = Math.floor(seconds / 60);
  return `${minutes} min`;
}
