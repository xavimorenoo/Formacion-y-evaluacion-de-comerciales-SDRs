import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router';
import { Library } from 'lucide-react';
import { EmptyState } from '../../shared/ui/EmptyState';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { spinLabels } from '../scenarios/types';
import { capabilities, learningKey, moderateMoment, moments, replays, type Moment } from './api';
import './learning.css';

const initial = { q: '', spin: '', objection: '', industry: '', persona: '', product: '' };

export function LearningPage() {
  const { selectedOrganizationId } = useWorkspace();
  const { session } = useAuth();
  if (!selectedOrganizationId)
    return (
      <EmptyState
        icon={Library}
        title="Selecciona una organización"
        description="La biblioteca pertenece a tu equipo."
      />
    );
  return (
    <LibraryContent
      key={`${session?.user.id}/${selectedOrganizationId}`}
      org={selectedOrganizationId}
    />
  );
}

function LibraryContent({ org }: { org: string }) {
  const { client, session } = useAuth();
  const queryClient = useQueryClient();
  const key = learningKey(session?.user.id ?? '', org);
  const [tab, setTab] = useState<'moments' | 'replays' | 'proposals'>('moments');
  const [draft, setDraft] = useState(initial);
  const [filters, setFilters] = useState(initial);
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState('');
  const params = new URLSearchParams({
    page: String(page),
    ...(tab === 'proposals' ? { status: 'PROPOSED' } : {}),
  });
  Object.entries(filters).forEach(([name, value]) => {
    if (value && (tab !== 'replays' || name === 'q')) params.set(name, value);
  });
  const encoded = params.toString();
  const config = useQuery({
    queryKey: [...key, 'config'],
    queryFn: ({ signal }) => capabilities(client, org, signal),
    gcTime: 0,
    retry: false,
  });
  const replayQuery = useQuery({
    queryKey: [...key, 'replays', encoded],
    enabled: tab === 'replays',
    queryFn: ({ signal }) => replays(client, org, encoded, signal),
    gcTime: 0,
    retry: false,
  });
  const momentQuery = useQuery({
    queryKey: [...key, 'moments', encoded],
    enabled: tab !== 'replays',
    queryFn: ({ signal }) => moments(client, org, encoded, signal),
    gcTime: 0,
    retry: false,
  });
  const moderation = useMutation({
    mutationFn: ({ item, status }: { item: Moment; status: 'PUBLISHED' | 'WITHDRAWN' }) =>
      moderateMoment(client, org, item, status),
    onSuccess: async () => {
      setNotice('Biblioteca actualizada.');
      await queryClient.invalidateQueries({ queryKey: key });
    },
  });
  const result = tab === 'replays' ? replayQuery : momentQuery;
  const total = result.data?.total ?? 0;
  function apply(event: FormEvent) {
    event.preventDefault();
    setFilters(draft);
    setPage(1);
  }
  function switchTab(value: typeof tab) {
    setTab(value);
    setPage(1);
    setNotice('');
  }
  const options = config.data?.options;
  const error = config.error ?? result.error;
  return (
    <>
      <title>Pein · Biblioteca del equipo</title>
      <header className="content-heading">
        <p className="learning-eyebrow">Aprender de conversaciones reales</p>
        <h1>Biblioteca del equipo</h1>
        <p>
          Replays compartidos y buenos momentos seleccionados por managers. Explora una pregunta,
          comprende su contexto y vuelve al turno exacto.
        </p>
      </header>
      <div className="learning-tabs" role="group" aria-label="Contenido de la biblioteca">
        <button type="button" aria-pressed={tab === 'moments'} onClick={() => switchTab('moments')}>
          Buenos momentos
        </button>
        <button type="button" aria-pressed={tab === 'replays'} onClick={() => switchTab('replays')}>
          Replays compartidos
        </button>
        {config.data?.can_propose ? (
          <button
            type="button"
            aria-pressed={tab === 'proposals'}
            onClick={() => switchTab('proposals')}
          >
            {config.data.can_publish ? 'Propuestas por revisar' : 'Mis propuestas'}
          </button>
        ) : null}
      </div>
      <form className="learning-filter-panel" onSubmit={apply}>
        <label>
          Buscar en la biblioteca
          <input
            type="search"
            maxLength={120}
            value={draft.q}
            onChange={(event) => setDraft({ ...draft, q: event.target.value })}
          />
        </label>
        {tab !== 'replays' ? (
          <div className="learning-filters">
            <label>
              SPIN
              <select
                value={draft.spin}
                onChange={(event) => setDraft({ ...draft, spin: event.target.value })}
              >
                <option value="">Todas las capas</option>
                {Object.entries(spinLabels).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {(['industry', 'persona', 'product', 'objection'] as const).map((name) => (
              <label key={name}>
                {
                  {
                    industry: 'Industria',
                    persona: 'Persona',
                    product: 'Producto',
                    objection: 'Objeción',
                  }[name]
                }
                <select
                  value={draft[name]}
                  onChange={(event) => setDraft({ ...draft, [name]: event.target.value })}
                >
                  <option value="">Todas las opciones</option>
                  {(
                    options?.[
                      (
                        {
                          industry: 'industries',
                          persona: 'personas',
                          product: 'products',
                          objection: 'objections',
                        } as const
                      )[name]
                    ] ?? []
                  ).map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              </label>
            ))}
          </div>
        ) : null}
        <div className="learning-actions">
          <button type="submit">Aplicar filtros</button>
          <button
            type="button"
            onClick={() => {
              setDraft(initial);
              setFilters(initial);
              setPage(1);
            }}
          >
            Limpiar filtros
          </button>
        </div>
      </form>
      {notice ? (
        <p role="status" className="learning-success">
          {notice}
        </p>
      ) : null}
      {moderation.error ? <p role="alert">{moderation.error.message}</p> : null}
      {error ? (
        <ErrorState
          title="No hemos podido abrir la biblioteca"
          description={error.message}
          retry={() => {
            void config.refetch();
            void result.refetch();
          }}
        />
      ) : result.isPending || config.isPending ? (
        <LoadingState label="Buscando contenido del equipo…" />
      ) : (
        <>
          <p className="learning-count">
            {total}{' '}
            {tab === 'replays'
              ? total === 1
                ? 'replay'
                : 'replays'
              : total === 1
                ? 'momento'
                : 'momentos'}{' '}
            · Página {page}
          </p>
          {!total ? (
            <EmptyState
              icon={Library}
              title={
                tab === 'proposals'
                  ? 'No hay propuestas pendientes'
                  : 'Todavía no hay contenido para estos filtros'
              }
              description={
                tab === 'replays'
                  ? 'Un manager puede compartir una llamada finalizada desde su informe.'
                  : 'Abre un replay compartido para descubrir sus turnos y proponer o publicar un buen momento.'
              }
            />
          ) : null}
          <section className="learning-grid" aria-label="Resultados de la biblioteca">
            {tab === 'replays'
              ? replayQuery.data?.items.map((item) => (
                  <article className="learning-card" key={item.id}>
                    <span className="learning-eyebrow">Replay interno · Solo lectura</span>
                    <h2>{item.title}</h2>
                    <p>{item.participant_name}</p>
                    <p className="learning-tags">
                      {item.industry} · {item.persona} · {item.product}
                    </p>
                    <Link className="button-link" to={`/replay/${org}/${item.id}`}>
                      Ver replay
                    </Link>
                  </article>
                ))
              : momentQuery.data?.items.map((item) => (
                  <article className="learning-card" key={item.id}>
                    <span className="learning-eyebrow">
                      {item.status === 'PROPOSED' ? 'Propuesta pendiente' : 'Selección confirmada'}
                      {item.draft.spin ? ` · ${spinLabels[item.draft.spin]}` : ''}
                    </span>
                    <h2>{item.draft.title}</h2>
                    <blockquote>{item.quote}</blockquote>
                    <p>{item.draft.explanation}</p>
                    <p className="learning-tags">
                      {item.industry} · {item.persona} · {item.product}
                      {item.draft.objection ? ` · ${item.draft.objection}` : ''}
                    </p>
                    <Link
                      className="button-link"
                      to={`/replay/${org}/${item.replay_id}?turn=${item.turn_id}`}
                    >
                      Ver turno en contexto
                    </Link>
                    {config.data?.can_publish ? (
                      <div className="learning-actions">
                        {item.status === 'PROPOSED' ? (
                          <button
                            type="button"
                            disabled={moderation.isPending}
                            onClick={() => moderation.mutate({ item, status: 'PUBLISHED' })}
                          >
                            Confirmar momento
                          </button>
                        ) : null}
                        <button
                          type="button"
                          disabled={moderation.isPending}
                          onClick={() => {
                            if (window.confirm('¿Retirar este momento de la biblioteca?'))
                              moderation.mutate({ item, status: 'WITHDRAWN' });
                          }}
                        >
                          Retirar momento
                        </button>
                      </div>
                    ) : null}
                  </article>
                ))}
          </section>
          {total > 12 ? (
            <nav className="learning-actions" aria-label="Páginas de la biblioteca">
              <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Anterior
              </button>
              <button type="button" disabled={page * 12 >= total} onClick={() => setPage(page + 1)}>
                Siguiente
              </button>
            </nav>
          ) : null}
        </>
      )}
    </>
  );
}
