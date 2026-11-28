import type { SupabaseClient } from '@supabase/supabase-js';
import type { components } from '../../shared/api/schema';
import { apiRequest } from '../../shared/api/client';

export type Assessment = components['schemas']['AssessmentView'];
export type Invitation = components['schemas']['InvitationCreated'];
export type InviteInput = components['schemas']['InvitationInput'];
export type Comparison = components['schemas']['PeerComparison'];
export const hiringPath = (organization: string) => `/organizations/${organization}/hiring`;
export const hiringKey = (user: string, organization: string, page: number) =>
  ['hiring', user, organization, page] as const;
export function getCandidates(
  client: SupabaseClient,
  organization: string,
  page: number,
  signal?: AbortSignal,
) {
  return apiRequest<Assessment[]>(client, `${hiringPath(organization)}?page=${page}`, {
    ...(signal ? { signal } : {}),
  });
}
export function getOwnAssessments(client: SupabaseClient, page: number, signal?: AbortSignal) {
  return apiRequest<Assessment[]>(client, `/hiring/me?page=${page}`, {
    ...(signal ? { signal } : {}),
  });
}
export function createInvitation(client: SupabaseClient, organization: string, body: InviteInput) {
  return apiRequest<Invitation>(client, hiringPath(organization), {
    method: 'POST',
    body: JSON.stringify(body),
  });
}
export function acceptInvitation(client: SupabaseClient, token: string) {
  return apiRequest<Assessment>(client, '/hiring/accept', {
    method: 'POST',
    body: JSON.stringify({ token }),
  });
}
export function startAssessment(
  client: SupabaseClient,
  assessment: Assessment,
  slot: string,
  pain_hypothesis: string,
) {
  return apiRequest<components['schemas']['CandidateStarted']>(
    client,
    `${hiringPath(assessment.organization_id)}/${assessment.id}/slots/${slot}/start`,
    { method: 'POST', body: JSON.stringify({ pain_hypothesis }) },
  );
}
export function compareCandidates(
  client: SupabaseClient,
  organization: string,
  ids: string[],
  signal?: AbortSignal,
) {
  const query = new URLSearchParams(ids.map((id) => ['assessment', id]));
  return apiRequest<Comparison[]>(client, `${hiringPath(organization)}/comparison?${query}`, {
    ...(signal ? { signal } : {}),
  });
}
export const statusLabels: Record<string, string> = {
  INVITED: 'Invitación pendiente',
  IN_PROGRESS: 'En curso',
  COMPLETED: 'Completada',
  EXPIRED: 'Caducada',
  REVOKED: 'Revocada',
  NOT_STARTED: 'Sin iniciar',
  RUNNING: 'Llamada en curso',
  ENDED: 'Finalizada',
};
