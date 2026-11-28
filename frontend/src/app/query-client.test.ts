import { onlineManager } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { queryClient } from './query-client';

afterEach(() => {
  onlineManager.setOnline(true);
  queryClient.clear();
});

it('fails an offline action immediately and never replays it on reconnection', async () => {
  onlineManager.setOnline(false);
  const send = vi.fn().mockRejectedValue(new TypeError('Network unavailable'));
  const action = queryClient.getMutationCache().build(queryClient, { mutationFn: send });
  await expect(action.execute(undefined)).rejects.toThrow('Network unavailable');
  expect(action.state.isPaused).toBe(false);
  onlineManager.setOnline(true);
  await queryClient.resumePausedMutations();
  expect(send).toHaveBeenCalledTimes(1);
});
