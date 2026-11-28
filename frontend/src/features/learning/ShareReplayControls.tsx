import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useAuth } from '../auth/context';
import { activeReplay, capabilities, learningKey, publishReplay, revokeReplay } from './api';
import './learning.css';

export function ShareReplayControls({
  org,
  call,
  participant,
  title,
}: {
  org: string;
  call: string;
  participant: string;
  title: string;
}) {
  const { client, session } = useAuth();
  const [consent, setConsent] = useState(false);
  const [command, setCommand] = useState(() => crypto.randomUUID());
  const config = useQuery({
    queryKey: [...learningKey(session?.user.id ?? '', org), 'config'],
    queryFn: ({ signal }) => capabilities(client, org, signal),
    retry: false,
    gcTime: 0,
  });
  const active = useQuery({
    queryKey: [...learningKey(session?.user.id ?? '', org), 'active', call],
    enabled: Boolean(config.data?.can_publish),
    queryFn: ({ signal }) => activeReplay(client, org, call, signal),
    gcTime: 0,
  });
  const publish = useMutation({
    mutationFn: () =>
      publishReplay(client, org, {
        id: command,
        simulation_id: call,
        title: title.slice(0, 160),
        ...(participant ? { participant_membership_id: participant } : {}),
      }),
    onSuccess: async () => {
      setConsent(false);
      await active.refetch();
    },
  });
  const revoke = useMutation({
    mutationFn: () => revokeReplay(client, org, active.data!.id),
    onSuccess: async () => {
      setCommand(crypto.randomUUID());
      await active.refetch();
    },
  });
  if (!config.data?.can_publish) return null;
  const error = publish.error ?? revoke.error ?? active.error;
  return (
    <section className="learning-share report-card" aria-label="Compartir replay">
      <h2>Compartir con el equipo</h2>
      {active.data ? (
        <>
          <p>
            El equipo puede consultar esta copia del informe. Retirarla oculta también sus momentos.
          </p>
          <div className="learning-actions">
            <Link className="button-link" to={`/replay/${org}/${active.data.id}`}>
              Abrir replay compartido
            </Link>
            <button
              type="button"
              disabled={revoke.isPending}
              onClick={() => {
                if (window.confirm('¿Retirar el acceso del equipo a este replay y sus momentos?'))
                  revoke.mutate();
              }}
            >
              {revoke.isPending ? 'Retirando…' : 'Retirar replay'}
            </button>
          </div>
        </>
      ) : (
        <>
          <p>
            Se comparte una copia del transcript, timeline y evaluación completada disponible ahora.
            Los usuarios actuales de la organización podrán verla; los candidatos quedan excluidos.
          </p>
          <label className="learning-consent">
            <input
              type="checkbox"
              checked={consent}
              onChange={(event) => setConsent(event.target.checked)}
            />
            He revisado el contenido y quiero compartirlo con el equipo.
          </label>
          <button
            type="button"
            disabled={!consent || publish.isPending || active.isPending || Boolean(active.error)}
            onClick={() => publish.mutate()}
          >
            {publish.isPending ? 'Compartiendo…' : 'Publicar replay interno'}
          </button>
        </>
      )}
      {error ? <p role="alert">{error.message}</p> : null}
    </section>
  );
}
