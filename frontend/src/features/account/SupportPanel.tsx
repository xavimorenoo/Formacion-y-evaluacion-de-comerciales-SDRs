import { type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { apiRequest } from '../../shared/api/client';
import { useAuth } from '../auth/context';
import type { Organization } from './types';

export function SupportPanel() {
  const { client } = useAuth();
  const support = useMutation({
    mutationFn: (id: string) =>
      apiRequest<Organization>(client, `/support/organizations/${id}`, { method: 'POST' }),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    support.mutate(String(new FormData(event.currentTarget).get('organization')).trim());
  }
  return (
    <section className="access-card organization-panel">
      <h2>Soporte de plataforma</h2>
      <p className="muted">
        Consulta los datos básicos de una organización. Cada acceso queda registrado en su
        auditoría.
      </p>
      <form className="form-stack" onSubmit={submit}>
        <label>
          Identificador de organización para soporte
          <input
            name="organization"
            required
            pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
          />
        </label>
        <button disabled={support.isPending}>Consultar organización</button>
      </form>
      {support.error && <p role="alert">{support.error.message}</p>}
      {support.data && !support.error && (
        <p role="status">
          {support.data.name} · {support.data.slug}
        </p>
      )}
    </section>
  );
}
