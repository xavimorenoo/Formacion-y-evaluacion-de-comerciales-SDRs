import { useQuery } from '@tanstack/react-query';
import { fetchReadiness } from './api';

export function useBackendStatus() {
  return useQuery({
    queryKey: ['system', 'readiness'],
    queryFn: ({ signal }) => fetchReadiness(signal),
  });
}
