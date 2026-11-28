import { useState, type FormEvent } from 'react';
import { Navigate, useLocation } from 'react-router';
import { useAuth } from './context';

export function LoginPage() {
  const { client, session } = useAuth();
  const location = useLocation();
  const target = (location.state as { replayReturnTo?: unknown } | null)?.replayReturnTo;
  const destination =
    typeof target === 'string' &&
    /^\/replay\/[0-9a-f-]{36}\/[0-9a-f-]{36}(?:\?[^#]*)?$/i.test(target)
      ? target
      : '/app';
  const [register, setRegister] = useState(false);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  if (session) return <Navigate to={destination} replace />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const credentials = {
      email: String(values.get('email')).trim(),
      password: String(values.get('password')),
    };
    setPending(true);
    setError('');
    setMessage('');
    try {
      const result = register
        ? await client.auth.signUp({
            ...credentials,
            options: { emailRedirectTo: `${window.location.origin}/login` },
          })
        : await client.auth.signInWithPassword(credentials);
      if (result.error) {
        setError(
          register
            ? 'No se ha podido crear la cuenta. Revisa el correo y la contraseña.'
            : 'No se ha podido entrar. Revisa tus datos y confirma tu correo.',
        );
      } else if (register && !result.data.session) {
        form.reset();
        setMessage('Revisa tu correo y abre el enlace de confirmación para activar el acceso.');
      }
    } catch {
      setError('No se pudo conectar. Inténtalo de nuevo.');
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="access-card login-card">
      <title>Pein · Acceso</title>
      <p className="eyebrow">Tu espacio de formación</p>
      <h1>{register ? 'Crea tu cuenta.' : 'Bienvenido a Pein.'}</h1>
      <p className="muted">
        {register
          ? 'Empieza con tu correo y una contraseña segura.'
          : 'Entra para acceder a tu perfil y a tus organizaciones.'}
      </p>
      <form onSubmit={(event) => void submit(event)} className="form-stack">
        <label>
          Correo electrónico
          <input name="email" type="email" autoComplete="email" required maxLength={254} />
        </label>
        <label>
          Contraseña
          <input
            name="password"
            type="password"
            autoComplete={register ? 'new-password' : 'current-password'}
            required
            minLength={register ? 12 : 1}
            maxLength={128}
          />
        </label>
        {register && <small>Mínimo 12 caracteres.</small>}
        {error && (
          <p role="alert" className="form-error">
            {error}
          </p>
        )}
        {message && (
          <p role="status" className="form-success">
            {message}
          </p>
        )}
        <button disabled={pending}>
          {pending ? 'Un momento…' : register ? 'Crear cuenta' : 'Entrar'}
        </button>
      </form>
      <button
        className="text-button"
        disabled={pending}
        onClick={() => {
          setRegister(!register);
          setError('');
          setMessage('');
        }}
      >
        {register ? 'Ya tengo cuenta' : 'Crear una cuenta'}
      </button>
      <p className="session-note">
        La sesión se mantiene en esta pestaña. Si recargas la página o la cierras, tendrás que
        volver a entrar.
      </p>
    </section>
  );
}
