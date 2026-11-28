import { useEffect, useState, type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useNavigate, Link } from 'react-router';
import { Brand } from '../../shared/ui/Brand';
import { useAuth } from '../auth/context';
import { LoginPage } from '../auth/LoginPage';
import { acceptInvitation } from './api';
import '../dashboard/dashboard.css';
import './hiring.css';

export function InvitationPage() {
  const { client, session } = useAuth();
  const navigate = useNavigate();
  const [token, setToken] = useState(
    () => new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '',
  );
  useEffect(() => {
    if (window.location.hash) window.history.replaceState(null, '', window.location.pathname);
  }, []);
  const acceptance = useMutation({
    mutationFn: () => acceptInvitation(client, token.trim()),
    onSuccess: () => void navigate('/candidate'),
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    acceptance.mutate();
  }
  return (
    <main className="hiring-standalone">
      <title>Pein · Invitación de candidato</title>
      <Brand to="/invitation" />
      <section className="dashboard-card">
        <p className="eyebrow">Selección</p>
        <h1>Tu invitación a Pein</h1>
        <p>
          Entra o crea una cuenta con el correo al que se ha dirigido la invitación. El enlace se
          utiliza una sola vez.
        </p>
        {!session ? (
          <LoginPage />
        ) : (
          <>
            <p>Cuenta: {session.user.email}</p>
            <form className="form-stack" onSubmit={submit}>
              <label>
                Token de invitación
                <input
                  type="password"
                  value={token}
                  onChange={(event) => setToken(event.target.value)}
                  autoComplete="off"
                  required
                  minLength={40}
                  maxLength={100}
                />
              </label>
              <button disabled={acceptance.isPending}>
                {acceptance.isPending ? 'Aceptando…' : 'Aceptar invitación'}
              </button>
            </form>
            <Link to="/candidate">Mis pruebas</Link>
          </>
        )}
        {!session ? (
          <p>
            Si necesitas confirmar tu correo, confirma la cuenta y vuelve a abrir el enlace de
            invitación.
          </p>
        ) : null}
        {acceptance.error ? <p role="alert">{acceptance.error.message}</p> : null}
      </section>
    </main>
  );
}
