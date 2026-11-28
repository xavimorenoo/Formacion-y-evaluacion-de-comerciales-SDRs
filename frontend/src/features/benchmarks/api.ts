import type { SupabaseClient } from '@supabase/supabase-js';
import { apiRequest } from '../../shared/api/client';
import type { components } from '../../shared/api/schema';

export type Benchmark = components['schemas']['BenchmarkScenario'];
export type Version = components['schemas']['BenchmarkVersion'];
export type Series = components['schemas']['BenchmarkSeries'];
export const benchmarkKey = (user: string, org: string) => ['benchmarks', user, org] as const;
export const getVersions = (client: SupabaseClient, org: string, signal: AbortSignal) =>
  apiRequest<Version[]>(client, `/organizations/${org}/benchmarks`, { signal });
export const getBenchmark = (
  client: SupabaseClient,
  org: string,
  version: string,
  page: number,
  signal: AbortSignal,
) =>
  apiRequest<Benchmark>(client, `/organizations/${org}/benchmarks/${version}?page=${page}`, {
    signal,
  });
