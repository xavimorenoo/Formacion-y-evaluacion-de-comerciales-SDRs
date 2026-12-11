import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Link, MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/client';
import type * as BenchmarkApi from '../benchmarks/api';
import type * as ReportApi from './api';
import { LearningReview } from './LearningReview';
import { ReportPage } from './ReportPage';
import type { Report, Result } from './types';

const api = vi.hoisted(() => ({
  getReport: vi.fn(),
  getTeamReport: vi.fn(),
  getHiringReport: vi.fn(),
  requestEvaluation: vi.fn(),
  getBenchmark: vi.fn(),
}));
vi.mock('./api', async (original) => ({ ...(await original<typeof ReportApi>()), ...api }));
vi.mock('../benchmarks/api', async (original) => ({
  ...(await original<typeof BenchmarkApi>()),
  getBenchmark: api.getBenchmark,
}));
vi.mock('../auth/context', () => ({
  useAuth: () => ({ client: {}, session: { user: { id: 'user' } } }),
}));

function report(status: string | null = 'PENDING'): Report {
  return {
    simulation_id: 'call',
    organization_id: 'org',
    branch_id: 'branch',
    scenario_title: 'Descubrimiento',
    scenario_version: 1,
    company_name: 'Empresa',
    prospect_name: 'Prospecto',
    pain_hypothesis: '<script>hipótesis</script>',
    started_at: '2026-10-08T10:00:00Z',
    ended_at: '2026-10-08T10:01:00Z',
    outcome: 'INCOMPLETE',
    turns: [
      {
        id: 'turn',
        turn_index: 1,
        speaker: 'SDR',
        text: '¿Cómo gestionáis esto?',
        active_seconds: 10,
        annotations: [],
      },
    ],
    timeline: [],
    state_points: [],
    coach: [],
    discarded_turn_count: 0,
    discarded_coach_count: 0,
    evaluation:
      status === null ? null : { id: 'job', status, attempts: 1, error_code: null, result: null },
  };
}

function result(): Result {
  return {
    rubric_version: 1,
    source_hash: 'hash',
    scenario_content_hash: 'hash',
    simulation_id: 'call',
    branch_id: 'branch',
    final_revision: 3,
    overall: 0,
    spin: [],
    dimensions: [{ name: 'LISTENING', score: null, basis: 'EVIDENCED_SEMANTIC_GRADE' }],
    facts: [],
    missed_opportunities: [],
    excluded_fact_keys: [],
    metrics: {
      sdr_words: 3,
      prospect_words: 0,
      sdr_talk_percent: 100,
      prospect_talk_percent: 0,
      talk_ratio_basis: 'TEXT_WORDS_APPROXIMATION',
      open_questions: 1,
      closed_questions: 0,
      unknown_questions: 0,
      noise_question_turns: 0,
      noise_active_seconds: 0,
      active_seconds: 60,
      confirmed_turn_seconds: 10,
      practice_seconds: 10,
      rewind_count: 0,
      coach_interventions: 0,
      discarded_coach_interventions: 0,
      assisted: false,
      pain_speaker: null,
      meeting_requested: 0,
      meeting_accepted: false,
      meeting_qualified: false,
      meeting_rejected: 0,
      outcome: 'INCOMPLETE',
      loss_reason: null,
      point_of_no_return: null,
    },
    semantic: {
      status: 'PARTIAL',
      feedback: [
        {
          criterion: 'LISTENING',
          grade: 'STRONG',
          explanation: 'Confianza insuficiente para puntuar la escucha.',
          confidence: 70,
          accepted: false,
          rejection_reason: 'LOW_CONFIDENCE',
          citations: [
            {
              turn_id: 'turn',
              turn_index: 1,
              speaker: 'SDR',
              start: 0,
              end: 22,
              quote: '¿Cómo gestionáis esto?',
            },
          ],
        },
      ],
    },
  };
}

function mount(team = false, hiring: 'manager' | 'candidate' | null = null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter
        initialEntries={[
          hiring
            ? `/${hiring === 'candidate' ? 'candidate' : 'hiring'}-report/org/assessment/call`
            : team
              ? '/team-report/org/member/call'
              : '/report/org/call',
        ]}
      >
        <Link to="/report/org/second">Otra llamada</Link>
        <Routes>
          <Route
            path="/hiring-report/:organizationId/:assessmentId/:simulationId"
            element={<ReportPage />}
          />
          <Route
            path="/candidate-report/:organizationId/:assessmentId/:simulationId"
            element={<ReportPage />}
          />
          <Route path="/report/:organizationId/:simulationId" element={<ReportPage />} />
          <Route
            path="/team-report/:organizationId/:participantId/:simulationId"
            element={<ReportPage />}
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('Post-call evaluation states', () => {
  beforeEach(() => {
    api.getReport.mockReset();
    api.getTeamReport.mockReset();
    api.getHiringReport.mockReset();
    api.requestEvaluation.mockReset();
    api.getBenchmark.mockReset();
  });

  it.each(['manager', 'candidate'] as const)(
    'reads the %s hiring report without requesting evaluation',
    async (role) => {
      api.getHiringReport.mockResolvedValue(report(null));
      mount(false, role);
      expect(await screen.findByText('Evaluación aún no solicitada')).toBeVisible();
      expect(screen.getByText('¿Cómo gestionáis esto?')).toBeVisible();
      expect(api.getHiringReport).toHaveBeenCalledWith(
        {},
        'org',
        'assessment',
        'call',
        role === 'candidate',
        expect.any(AbortSignal),
      );
      expect(api.getReport).not.toHaveBeenCalled();
      expect(api.requestEvaluation).not.toHaveBeenCalled();
      expect(screen.queryByRole('link', { name: 'Elegir otra práctica' })).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole('button', { name: 'Actualizar estado' }));
      await waitFor(() => expect(api.getHiringReport).toHaveBeenCalledTimes(2));
      expect(api.requestEvaluation).not.toHaveBeenCalled();
    },
  );

  it('reads the selected SDR report without requesting its missing evaluation or exposing call controls', async () => {
    api.getTeamReport.mockResolvedValue(report(null));
    mount(true);
    expect(await screen.findByText('Evaluación aún no solicitada')).toBeVisible();
    expect(screen.getByText('¿Cómo gestionáis esto?')).toBeVisible();
    expect(api.getTeamReport).toHaveBeenCalledWith(
      {},
      'org',
      'member',
      'call',
      expect.any(AbortSignal),
    );
    expect(api.getReport).not.toHaveBeenCalled();
    expect(api.requestEvaluation).not.toHaveBeenCalled();
    expect(screen.queryByRole('link', { name: /Volver a la llamada/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Elegir otra práctica' })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Actualizar estado' }));
    await waitFor(() => expect(api.getTeamReport).toHaveBeenCalledTimes(2));
    expect(api.requestEvaluation).not.toHaveBeenCalled();
  });

  it('keeps transcript available while pending and can recover a completed job', async () => {
    api.getReport.mockResolvedValueOnce(report());
    mount();
    expect(await screen.findByText('Preparando la evaluación')).toBeVisible();
    expect(screen.getByText('¿Cómo gestionáis esto?')).toBeVisible();
    expect(api.requestEvaluation).not.toHaveBeenCalled();
    const completed = report('COMPLETED');
    completed.evaluation!.result = result();
    api.getReport.mockResolvedValue(completed);
    await userEvent.click(screen.getByRole('button', { name: 'Actualizar estado' }));
    expect(await screen.findByText('Puntuación global')).toBeVisible();
    expect(screen.getByText('<script>hipótesis</script>')).toBeVisible();
    expect(document.querySelector('.report-page script')).toBeNull();
  });

  it('shows terminal failure without fabricated scores or automatic retries', async () => {
    api.getReport.mockResolvedValue(report('FAILED'));
    mount();
    expect(await screen.findByText('La evaluación no pudo completarse')).toBeVisible();
    expect(screen.queryByText('Puntuación global')).not.toBeInTheDocument();
    expect(screen.getByText('¿Cómo gestionáis esto?')).toBeVisible();
    expect(api.requestEvaluation).not.toHaveBeenCalled();
  });

  it('requests a missing evaluation, exposes a retry and resets the request on a different call', async () => {
    api.getReport.mockResolvedValue(report(null));
    api.requestEvaluation.mockRejectedValue(new ApiError(503, 'No disponible.'));
    mount();
    expect(await screen.findByText('No hemos podido solicitar la evaluación')).toBeVisible();
    expect(api.requestEvaluation).toHaveBeenCalledTimes(1);
    api.getReport.mockResolvedValue(report('RUNNING'));
    api.requestEvaluation.mockResolvedValue({});
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => expect(api.getReport).toHaveBeenCalledTimes(2));
    api.getReport.mockResolvedValue({ ...report(null), simulation_id: 'second' });
    await userEvent.click(screen.getByRole('link', { name: 'Otra llamada' }));
    await waitFor(() => expect(api.requestEvaluation).toHaveBeenCalledWith({}, 'org', 'second'));
  });

  it('links a rejected semantic citation to its exact turn without assigning its grade as score', async () => {
    const onSelect = vi.fn();
    render(<LearningReview report={report()} result={result()} onSelect={onSelect} />);
    const listening = screen.getByRole('heading', { name: 'Escucha N/A' }).closest('article')!;
    expect(listening).toHaveTextContent('Evidencia insuficiente, sin puntuación');
    await userEvent.click(screen.getByRole('button', { name: /¿Cómo gestionáis esto\?/ }));
    expect(onSelect).toHaveBeenCalledWith({
      turnId: 'turn',
      start: 0,
      end: 22,
      quote: '¿Cómo gestionáis esto?',
    });
  });

  it('prioritizes the best available exercise and repeats the exact scenario version', async () => {
    const data = report('COMPLETED');
    data.scenario_version_id = 'version-one';
    const scored = result();
    const opportunity = (
      key: string,
      weight: number,
      available: boolean,
      approach: string,
    ): Result['missed_opportunities'][number] => ({
      key,
      name: key,
      description: key,
      layer: 'PROBLEM',
      weight,
      available_during_call: available,
      missing_at_close: [],
      importance: key,
      suggested_approach: approach,
    });
    scored.overall = 74;
    scored.missed_opportunities = [
      opportunity('first', 10, true, 'Empieza por una pregunta general.'),
      opportunity('sealed', 50, false, 'Pregunta por un dato inaccesible.'),
      opportunity('main', 20, true, 'Pregunta qué provoca los retrasos.'),
    ];
    const feedback = scored.semantic.feedback[0]!;
    feedback.accepted = true;
    feedback.rejection_reason = null;
    data.evaluation!.result = scored;
    api.getReport.mockResolvedValue(data);
    api.getBenchmark.mockResolvedValue({
      version: { scenario_id: 'scenario', scenario_version_id: 'version-one', available: true },
    });
    mount();

    await screen.findByRole('heading', { name: 'Informe de práctica' });
    const summary = within(screen.getByRole('region', { name: 'Resultado de la llamada' }));
    expect(summary.getByText('Puntuación global')).toBeVisible();
    expect(summary.getByText('Pregunta qué provoca los retrasos.')).toBeVisible();
    expect(summary.queryByText('Pregunta por un dato inaccesible.')).not.toBeInTheDocument();
    expect(summary.queryByText('Empieza por una pregunta general.')).not.toBeInTheDocument();
    expect(await summary.findByRole('link', { name: 'Repetir práctica' })).toHaveAttribute(
      'href',
      '/app/training/scenario?version=version-one&organization=org',
    );
    await userEvent.click(summary.getByRole('button', { name: 'Ir al turno 1' }));
    expect(document.getElementById('report-turn-turn')).toHaveClass('is-selected');
  });
});
