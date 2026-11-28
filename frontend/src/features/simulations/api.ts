import type { SupabaseClient } from '@supabase/supabase-js';
import { apiRequest } from '../../shared/api/client';
import { apiBaseUrl } from '../../shared/config/environment';
import type {
  Briefing,
  CoachingRequest,
  CoachMode,
  SimulationSession,
  TrainingCatalog,
} from './types';

const organizationPath = (organizationId: string) => `/organizations/${organizationId}`;

export const trainingKeys = {
  catalog: (userId: string, organizationId: string) =>
    ['training', userId, organizationId] as const,
  briefing: (userId: string, organizationId: string, scenarioId: string, versionId = '') =>
    ['training-briefing', userId, organizationId, scenarioId, versionId] as const,
  session: (userId: string, organizationId: string, simulationId: string) =>
    ['simulation', userId, organizationId, simulationId] as const,
};

export function getTrainingCatalog(
  client: SupabaseClient,
  organizationId: string,
  signal?: AbortSignal,
) {
  return apiRequest<TrainingCatalog>(client, `${organizationPath(organizationId)}/training`, {
    ...(signal ? { signal } : {}),
  });
}

export function getBriefing(
  client: SupabaseClient,
  organizationId: string,
  scenarioId: string,
  signal?: AbortSignal,
  versionId = '',
) {
  return apiRequest<Briefing>(
    client,
    `${organizationPath(organizationId)}/training/${scenarioId}${versionId ? `?version_id=${encodeURIComponent(versionId)}` : ''}`,
    { ...(signal ? { signal } : {}) },
  );
}

export function startSimulation(
  client: SupabaseClient,
  organizationId: string,
  scenarioVersionId: string,
  painHypothesis: string,
  coachMode: CoachMode = 'OFF',
) {
  return apiRequest<SimulationSession>(client, `${organizationPath(organizationId)}/simulations`, {
    method: 'POST',
    body: JSON.stringify({
      scenario_version_id: scenarioVersionId,
      pain_hypothesis: painHypothesis,
      coach_mode: coachMode,
    }),
  });
}

export function getSimulation(
  client: SupabaseClient,
  organizationId: string,
  simulationId: string,
  signal?: AbortSignal,
) {
  return apiRequest<SimulationSession>(
    client,
    `${organizationPath(organizationId)}/simulations/${simulationId}`,
    { ...(signal ? { signal } : {}) },
  );
}

export function endSimulation(
  client: SupabaseClient,
  organizationId: string,
  simulationId: string,
  expectedRevision: number,
) {
  return apiRequest<SimulationSession>(
    client,
    `${organizationPath(organizationId)}/simulations/${simulationId}/end`,
    { method: 'POST', body: JSON.stringify({ expected_revision: expectedRevision }) },
  );
}

export function actOnCoach(
  client: SupabaseClient,
  organizationId: string,
  simulationId: string,
  body: CoachingRequest,
) {
  return apiRequest<SimulationSession>(
    client,
    `${organizationPath(organizationId)}/simulations/${simulationId}/coach`,
    { method: 'POST', body: JSON.stringify(body) },
  );
}

export function realtimeUrl(organizationId: string, simulationId: string): string {
  const url = new URL(
    `${apiBaseUrl}/v1${organizationPath(organizationId)}/simulations/${simulationId}/live`,
    window.location.href,
  );
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  return url.toString();
}
