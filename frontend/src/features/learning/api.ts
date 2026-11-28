import type { SupabaseClient } from '@supabase/supabase-js';
import type { components } from '../../shared/api/schema';
import { apiRequest } from '../../shared/api/client';

export type Replay = components['schemas']['ReplaySummary'];
export type Moment = components['schemas']['GreatMoment'];
export type Detail = components['schemas']['ReplayDetail'];
export type Capabilities = components['schemas']['LearningCapabilities'];
export const learningKey = (user: string, org: string) => ['learning', user, org] as const;
const base = (org: string) => `/organizations/${org}/learning`;

export const capabilities = (client: SupabaseClient, org: string, signal?: AbortSignal) =>
  apiRequest<Capabilities>(client, `${base(org)}/config`, { ...(signal ? { signal } : {}) });
export const replays = (client: SupabaseClient, org: string, params: string, signal: AbortSignal) =>
  apiRequest<components['schemas']['ReplayPage']>(client, `${base(org)}/replays?${params}`, {
    signal,
  });
export const moments = (client: SupabaseClient, org: string, params: string, signal: AbortSignal) =>
  apiRequest<components['schemas']['MomentPage']>(client, `${base(org)}/moments?${params}`, {
    signal,
  });
export const replay = (client: SupabaseClient, org: string, id: string, signal: AbortSignal) =>
  apiRequest<Detail>(client, `${base(org)}/replays/${id}`, { signal });
export const activeReplay = (
  client: SupabaseClient,
  org: string,
  call: string,
  signal: AbortSignal,
) => apiRequest<Replay | null>(client, `${base(org)}/replays/by-simulation/${call}`, { signal });
export const publishReplay = (
  client: SupabaseClient,
  org: string,
  data: components['schemas']['PublishReplay'],
) =>
  apiRequest<Replay>(client, `${base(org)}/replays`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
export const revokeReplay = (client: SupabaseClient, org: string, id: string) =>
  apiRequest(client, `${base(org)}/replays/${id}/revoke`, { method: 'POST' });
export const createMoment = (
  client: SupabaseClient,
  org: string,
  data: components['schemas']['CreateMoment'],
) =>
  apiRequest<Moment>(client, `${base(org)}/moments`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
export const moderateMoment = (
  client: SupabaseClient,
  org: string,
  item: Moment,
  status: 'PUBLISHED' | 'WITHDRAWN',
) =>
  apiRequest<Moment>(client, `${base(org)}/moments/${item.id}`, {
    method: 'PATCH',
    body: JSON.stringify({ expected_revision: item.revision, status }),
  });
