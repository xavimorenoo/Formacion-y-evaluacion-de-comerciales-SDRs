import { Outlet } from 'react-router';
import { PwaProvider } from '../shared/pwa/PwaProvider';
import { PwaPrompt } from '../shared/pwa/PwaPrompt';

export function RootFrame() {
  return (
    <PwaProvider>
      <Outlet />
      <PwaPrompt />
    </PwaProvider>
  );
}
