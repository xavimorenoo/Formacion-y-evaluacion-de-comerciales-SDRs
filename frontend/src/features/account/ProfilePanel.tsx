import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '../../shared/api/client';
import { useAuth } from '../auth/context';
import type { Profile } from './types';

export function ProfilePanel({ profile }: { profile: Profile }) {
  const { client } = useAuth();
  const queries = useQueryClient();
  const [name, setName] = useState(profile.display_name);
  const update = useMutation({
    mutationFn: () =>
      apiRequest<Profile>(client, '/me', {
        method: 'PATCH',
        body: JSON.stringify({ display_name: name.trim() }),
      }),
    onSuccess: () => queries.invalidateQueries({ queryKey: ['account'] }),
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    update.mutate();
  }
  return (
    <section className="access-card">
      <h2>Mi perfil</h2>
      <p className="muted">{profile.email}</p>
      <form className="form-stack" onSubmit={submit}>
        <label>
          Nombre visible
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            maxLength={100}
            autoComplete="name"
          />
        </label>
        <button disabled={update.isPending || !name.trim()}>
          {update.isPending ? 'Guardando…' : 'Guardar perfil'}
        </button>
        {update.isSuccess && <p role="status">Perfil guardado.</p>}
        {update.error && (
          <p role="alert" className="form-error">
            {update.error.message}
          </p>
        )}
      </form>
      <details>
        <summary>Identificador para unirme a un equipo</summary>
        <p className="identifier">{profile.id}</p>
        <p className="muted">
          Comparte este identificador con el administrador de tu organización.
        </p>
      </details>
      {profile.platform_roles.includes('SuperAdmin') && (
        <p className="role-badge">Administrador de plataforma</p>
      )}
    </section>
  );
}
