import { useQuery } from '@tanstack/react-query';
import { UsersRound } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { EmptyState } from '../../shared/ui/EmptyState';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { DashboardFilters } from '../dashboard/DashboardFilters';
import { AttemptHistory } from '../dashboard/AttemptHistory';
import { PerformanceReview } from '../dashboard/PerformanceReview';
import { date, readFilters } from '../dashboard/types';
import { getDetail, getTeam, teamKey } from './api';
import { TeamAssignments } from './TeamAssignments';
import { TeamInsights } from './TeamInsights';
import { teamReportUrl, type Team, type Detail } from './types';
import '../dashboard/dashboard.css';
import './team.css';

export function TeamPage() {
  const { participantId = '' } = useParams();
  const { client, session } = useAuth();
  const { selectedOrganizationId: organization } = useWorkspace();
  const [search, setSearch] = useSearchParams();
  const [calendarDate] = useState(() => new Date());
  const filters = readFilters(search, calendarDate);
  const name = search.get('search') ?? '';
  const requestedPage = Number(search.get('assignment_page') ?? 1);
  const assignmentPage =
    Number.isSafeInteger(requestedPage) && requestedPage > 0 && requestedPage <= 10000
      ? requestedPage
      : 1;
  const query = useQuery<Team | Detail>({
    queryKey: teamKey(
      session?.user.id ?? '',
      organization,
      participantId,
      filters,
      name,
      assignmentPage,
    ),
    enabled: Boolean(organization),
    gcTime: 0,
    retry: false,
    queryFn: ({ signal }) =>
      participantId
        ? getDetail(client, organization, participantId, filters, signal)
        : getTeam(client, organization, filters, name, assignmentPage, signal),
  });
  const data = query.error ? undefined : query.data;
  const detail = data && 'member' in data ? data : undefined;
  const team = data && 'members' in data ? data : undefined;
  const options =
    detail?.dashboard.scenarios ??
    (team
      ? [
          ...new Map([
            ...team.versions.map(
              (item) => [item.scenario_id, { id: item.scenario_id, title: item.title }] as const,
            ),
            ...team.scenarios.map(
              (item) => [item.scenario_id, { id: item.scenario_id, title: item.title }] as const,
            ),
          ]).values(),
        ]
      : []);
  function paginate(page: number, assignment = false) {
    const next = new URLSearchParams(search);
    next.set(assignment ? 'assignment_page' : 'page', String(page));
    void setSearch(next);
  }
  const returnSearch = new URLSearchParams(search);
  returnSearch.delete('page');
  returnSearch.delete('assignment_page');
  const report = (simulation: string) => teamReportUrl(organization, participantId, simulation);
  return (
    <>
      <title>{participantId ? 'Pein · Detalle del SDR' : 'Pein · Equipo'}</title>
      <header className="content-heading dashboard-heading">
        <div>
          <h1>
            {detail
              ? `Práctica de ${detail.member.display_name}`
              : participantId
                ? 'Detalle del SDR'
                : 'Tu equipo, en práctica.'}
          </h1>
          <p>
            {participantId
              ? 'Revisa sus intentos, progreso y evidencias. Los informes se abren en modo de solo lectura.'
              : 'Acompaña a tus SDRs con datos de sus llamadas y asigna la siguiente práctica.'}
          </p>
        </div>
        {participantId ? (
          <Link className="quiet-link" to={`/app/team?${returnSearch}`}>
            Volver al equipo →
          </Link>
        ) : (
          <a className="button-link" href="#team-assignments-title">
            Asignar práctica
          </a>
        )}
      </header>
      {!organization ? (
        <EmptyState
          icon={UsersRound}
          title="Selecciona una organización"
          description="Entra en Cuenta y selecciona tu empresa para revisar el equipo."
        />
      ) : (
        <>
          <DashboardFilters
            className={participantId ? '' : 'team-filters'}
            key={`${organization}-${participantId}-${search}`}
            filters={filters}
            scenarios={options}
            apply={(next) => void setSearch(next)}
            label={participantId ? 'Filtrar prácticas del SDR' : 'Filtrar equipo'}
            {...(participantId ? {} : { searchText: name })}
          />
          {query.isPending ? (
            <LoadingState label="Cargando la práctica del equipo…" />
          ) : query.error ? (
            <ErrorState
              title="No hemos podido cargar el equipo"
              description={query.error.message}
              retry={() => void query.refetch()}
            />
          ) : data ? (
            <div className="dashboard-content">
              <nav className="dashboard-view-links" aria-label="Revisar equipo">
                <button
                  className="secondary-button"
                  disabled={query.isFetching}
                  onClick={() => void query.refetch()}
                >
                  Actualizar equipo
                </button>
                <span className="dashboard-method">
                  SDRs activos · fechas UTC · datos de llamadas persistidas
                </span>
              </nav>
              {team ? (
                <>
                  <div className="dashboard-stats">
                    <article>
                      <span>SDRs seleccionados</span>
                      <strong>{team.total_members}</strong>
                    </article>
                    <article>
                      <span>Intentos en el intervalo</span>
                      <strong>{team.total_attempts}</strong>
                    </article>
                    <article>
                      <span>Evaluadas en la muestra</span>
                      <strong>
                        {team.series.reduce((sum, series) => sum + series.evaluated_attempts, 0)}
                      </strong>
                    </article>
                  </div>
                  {team.sample_truncated ? (
                    <p role="status">
                      Las medias y comparaciones usan los {team.sample_limit} intentos más recientes
                      de {team.total_attempts}. Los totales por SDR incluyen todos sus intentos del
                      intervalo. Reduce los filtros para analizar otra muestra.
                    </p>
                  ) : null}
                  <section className="dashboard-panel" aria-labelledby="team-members-title">
                    <h2 id="team-members-title">SDRs de tu empresa</h2>
                    <p className="dashboard-method">
                      Orden por nombre. «Evaluadas» cuenta sólo llamadas de la muestra global; cero
                      no indica ausencia de evaluaciones anteriores.
                    </p>
                    <ul className="team-roster">
                      {team.members.map((item) => (
                        <li key={item.member.id}>
                          <div>
                            <strong>{item.member.display_name}</strong>
                            <p>
                              {item.last_attempt_at
                                ? `Última práctica: ${date(item.last_attempt_at)}`
                                : 'Sin prácticas en el intervalo'}
                            </p>
                          </div>
                          <dl>
                            <div>
                              <dt>Intentos</dt>
                              <dd>{item.total_attempts}</dd>
                            </div>
                            <div>
                              <dt>Evaluadas en muestra</dt>
                              <dd>{item.sampled_evaluations}</dd>
                            </div>
                            <div>
                              <dt>Asignaciones pendientes</dt>
                              <dd>{item.pending_assignments}</dd>
                            </div>
                          </dl>
                          <Link
                            className="quiet-link"
                            to={`/app/team/${item.member.id}?${returnSearch}`}
                          >
                            Ver detalle →
                          </Link>
                        </li>
                      ))}
                    </ul>
                    {!team.total_members ? (
                      <p>
                        No hay SDRs activos que coincidan. Revisa los filtros o añade miembros desde
                        Cuenta.
                      </p>
                    ) : null}
                    <nav className="dashboard-pagination" aria-label="Páginas del equipo">
                      <button
                        className="secondary-button"
                        disabled={team.page <= 1}
                        onClick={() => paginate(team.page - 1)}
                      >
                        Anterior
                      </button>
                      <span>
                        Equipo · Página {team.page} de{' '}
                        {Math.max(1, Math.ceil(team.total_members / team.page_size))}
                      </span>
                      <button
                        className="secondary-button"
                        disabled={team.page * team.page_size >= team.total_members}
                        onClick={() => paginate(team.page + 1)}
                      >
                        Siguiente
                      </button>
                    </nav>
                  </section>
                  <TeamInsights
                    data={team}
                    organization={organization}
                    detailSearch={returnSearch.toString()}
                  />
                  <TeamAssignments
                    key={organization}
                    data={team}
                    organization={organization}
                    asOf={query.dataUpdatedAt}
                    saved={() => query.refetch()}
                    paginate={(page) => paginate(page, true)}
                  />
                </>
              ) : detail ? (
                <>
                  {detail.dashboard.sample_truncated ? (
                    <p role="status">
                      El progreso usa los {detail.dashboard.sample_limit} intentos más recientes;
                      total: {detail.dashboard.total_attempts}.
                    </p>
                  ) : null}
                  <AttemptHistory
                    data={detail.dashboard}
                    organization={organization}
                    paginate={(page) => paginate(page)}
                    readOnly
                    reportLink={report}
                  />
                  {detail.dashboard.series.length ? (
                    detail.dashboard.series.map((series, index) => (
                      <PerformanceReview
                        key={index}
                        series={series}
                        organization={organization}
                        reportLink={report}
                      />
                    ))
                  ) : (
                    <p>No hay evaluaciones completadas para analizar.</p>
                  )}
                  <section className="dashboard-panel">
                    <h2>Asignaciones del SDR</h2>
                    {detail.dashboard.assignments.length ? (
                      <ul className="team-assignment-list">
                        {detail.dashboard.assignments.map((item) => (
                          <li key={item.id}>
                            <div>
                              <strong>
                                {item.scenario_title} · v{item.version_number}
                              </strong>
                              <p>
                                {item.completed_attempts
                                  ? 'Completada'
                                  : !item.available
                                    ? 'Escenario archivado'
                                    : item.due_at &&
                                        new Date(item.due_at).getTime() < query.dataUpdatedAt
                                      ? 'Plazo vencido'
                                      : 'Pendiente'}{' '}
                                · {item.completed_attempts} llamadas completadas
                                {item.due_at ? ` · Plazo: ${date(item.due_at)}` : ''}
                              </p>
                            </div>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p>No hay asignaciones activas para este SDR.</p>
                    )}
                  </section>
                </>
              ) : null}
            </div>
          ) : null}
        </>
      )}
    </>
  );
}
