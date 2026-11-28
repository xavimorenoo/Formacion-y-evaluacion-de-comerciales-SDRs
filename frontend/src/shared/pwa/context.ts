import { createContext, useContext } from 'react';

export interface PwaState {
  online: boolean;
  installed: boolean;
  canInstall: boolean;
  installing: boolean;
  installError: string;
  install: () => Promise<void>;
  offlineReady: boolean;
  dismissOffline: () => void;
  updateAvailable: boolean;
  activated: boolean;
  updating: boolean;
  checking: boolean;
  canCheck: boolean;
  updateError: string;
  registrationError: boolean;
  update: () => Promise<void>;
  check: () => Promise<void>;
}

export const PwaContext = createContext<PwaState | null>(null);

export function usePwa() {
  const value = useContext(PwaContext);
  if (!value) throw new Error('PWA provider is missing.');
  return value;
}
