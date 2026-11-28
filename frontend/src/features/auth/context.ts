import { createContext, useContext } from 'react';
import type { Session, SupabaseClient } from '@supabase/supabase-js';

export type AuthState = { client: SupabaseClient; session: Session | null };
export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) throw new Error('Authentication provider is missing.');
  return state;
}
