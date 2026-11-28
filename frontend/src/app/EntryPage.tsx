import { Navigate } from 'react-router';
import { useAuth } from '../features/auth/context';

export function EntryPage() {
  const { session } = useAuth();
  return <Navigate to={session ? '/app' : '/login'} replace />;
}
