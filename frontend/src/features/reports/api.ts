import type { SupabaseClient } from '@supabase/supabase-js';
import { apiRequest } from '../../shared/api/client';
import type { Report } from './types';

export const reportKey = (
  user: string,
  organization: string,
  simulation: string,
  participant = '',
) => ['post-call-report', user, organization, simulation, participant] as const;
const path = (organization: string, simulation: string) =>
  `/organizations/${organization}/simulations/${simulation}`;

export function getReport(
  client: SupabaseClient,
  organization: string,
  simulation: string,
  signal?: AbortSignal,
) {
  return apiRequest<Report>(client, `${path(organization, simulation)}/report`, {
    ...(signal ? { signal } : {}),
  });
}
export function requestEvaluation(
  client: SupabaseClient,
  organization: string,
  simulation: string,
) {
  return apiRequest(client, `${path(organization, simulation)}/evaluation`, { method: 'POST' });
}

export function getTeamReport(
  client: SupabaseClient,
  organization: string,
  participant: string,
  simulation: string,
  signal?: AbortSignal,
) {
  return apiRequest<Report>(
    client,
    `/organizations/${organization}/analytics/team/${participant}/reports/${simulation}`,
    {
      ...(signal ? { signal } : {}),
    },
  );
}

export function getHiringReport(
  client: SupabaseClient,
  organization: string,
  assessment: string,
  simulation: string,
  candidate: boolean,
  signal?: AbortSignal,
) {
  return apiRequest<Report>(
    client,
    `/organizations/${organization}/hiring/${assessment}/${candidate ? 'candidate-reports' : 'reports'}/${simulation}`,
    { ...(signal ? { signal } : {}) },
  );
}
