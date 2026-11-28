import type { SupabaseClient } from '@supabase/supabase-js';
import { apiRequest } from '../../shared/api/client';
import type { components } from '../../shared/api/schema';
import type { ScenarioBuilder, ScenarioCatalog, ScenarioDraftUpdate } from './types';

const basePath = (organizationId: string) => `/organizations/${organizationId}/scenarios`;

export const scenarioKeys = {
  catalog: (userId: string, organizationId: string) =>
    ['scenarios', userId, organizationId] as const,
  detail: (userId: string, organizationId: string, scenarioId: string) =>
    ['scenario', userId, organizationId, scenarioId] as const,
};

export function getScenarioCatalog(
  client: SupabaseClient,
  organizationId: string,
  signal?: AbortSignal,
) {
  return apiRequest<ScenarioCatalog>(client, basePath(organizationId), {
    ...(signal ? { signal } : {}),
  });
}

export function createScenario(
  client: SupabaseClient,
  organizationId: string,
  input: components['schemas']['ScenarioCreate'],
) {
  return apiRequest<ScenarioBuilder>(client, basePath(organizationId), {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export function getScenario(
  client: SupabaseClient,
  organizationId: string,
  scenarioId: string,
  signal?: AbortSignal,
) {
  return apiRequest<ScenarioBuilder>(client, `${basePath(organizationId)}/${scenarioId}`, {
    ...(signal ? { signal } : {}),
  });
}

export function saveScenarioDraft(
  client: SupabaseClient,
  organizationId: string,
  scenarioId: string,
  draft: ScenarioDraftUpdate,
) {
  return apiRequest<ScenarioBuilder>(client, `${basePath(organizationId)}/${scenarioId}/draft`, {
    method: 'PUT',
    body: JSON.stringify(draft),
  });
}

export function publishScenario(
  client: SupabaseClient,
  organizationId: string,
  scenarioId: string,
  revision: number,
  reviewedGeneration = false,
) {
  return apiRequest<components['schemas']['PublishedVersionResponse']>(
    client,
    `${basePath(organizationId)}/${scenarioId}/publish`,
    { method: 'POST', body: JSON.stringify({ revision, reviewed_generation: reviewedGeneration }) },
  );
}

export function generateScenarioDraft(
  client: SupabaseClient,
  organizationId: string,
  input: components['schemas']['GenerationRequest'],
) {
  return apiRequest<ScenarioBuilder>(client, `${basePath(organizationId)}/generate-draft`, {
    method: 'POST',
    body: JSON.stringify(input),
    signal: AbortSignal.timeout(60_000),
  });
}

export function setScenarioArchived(
  client: SupabaseClient,
  organizationId: string,
  scenarioId: string,
  archived: boolean,
) {
  return apiRequest<ScenarioBuilder>(client, `${basePath(organizationId)}/${scenarioId}/state`, {
    method: 'PATCH',
    body: JSON.stringify({ archived }),
  });
}
