import { spinLabels } from '../scenarios/types';
import { PracticeSummary, type PracticeSummaryContext } from './PracticeSummary';
import { painLabels, score, time, type Result } from './types';
import type { components } from '../../shared/api/schema';

export function ScoreSummary({
  result,
  voice,
  participantLabel = 'tú',
  practice,
}: {
  result: Result;
  voice?: components['schemas']['VoiceStatistics'] | null;
  participantLabel?: string;
  practice?: PracticeSummaryContext | undefined;
}) {
  const metrics = result.metrics;
  const completeVoice = voice?.status === 'COMPLETE';
  const sdrShare = completeVoice ? voice.sdr_percent : metrics.sdr_talk_percent;
  const prospectShare = completeVoice ? voice.prospect_percent : metrics.prospect_talk_percent;
  return (
    <section id="report-summary" aria-labelledby="summary-heading">
      <h2 id="summary-heading" className={practice ? 'visually-hidden' : undefined}>
        Resultado de la llamada
      </h2>
      {practice ? (
        <PracticeSummary
          {...practice}
          result={result}
          overall={<OverallScore result={result} />}
          spin={<SpinSummary result={result} compact />}
        />
      ) : (
        <div className="report-score-grid">
          <OverallScore result={result} />
          <SpinSummary result={result} />
        </div>
      )}
      <p className="report-note">
        Pesos iniciales, sin calibración empírica. Cada hecho cuenta una vez: descubierto por
        pregunta = 100 %; ofrecido = 25 %. Público y ruido quedan excluidos. Si no hay hechos
        puntuables, se redistribuye el peso de extracción.
      </p>
      <div className="report-metric-grid">
        <article className="report-card">
          <h3>Participación</h3>
          <p className="report-metric">
            {sdrShare == null ? 'N/A' : `${score(sdrShare)} %`} <small>{participantLabel}</small>
          </p>
          <p>Prospecto: {prospectShare == null ? 'N/A' : `${score(prospectShare)} %`}</p>
          <p className="report-note">
            {completeVoice
              ? `Por duración de audio registrado: ${(voice.sdr_duration_ms / 1000).toFixed(1)} s / ${(voice.prospect_duration_ms / 1000).toFixed(1)} s. La grabación incluye silencios y el prospecto usa la primera síntesis disponible.`
              : `${metrics.sdr_words} / ${metrics.prospect_words} palabras. Aproximación por texto, sin medir duración de habla.`}
            {voice?.status === 'PARTIAL'
              ? ` Voz parcial: ${voice.covered_turns}/${voice.expected_turns} turnos con audio; se mantiene la aproximación por texto.`
              : ''}
            {voice?.is_fake
              ? ' Duraciones del modo de prueba; no representan una llamada real.'
              : ''}
          </p>
        </article>
        <article className="report-card">
          <h3>Preguntas y foco</h3>
          <dl className="report-definition">
            <div>
              <dt>Abiertas / cerradas</dt>
              <dd>
                {metrics.open_questions} / {metrics.closed_questions}
              </dd>
            </div>
            <div>
              <dt>Ambiguas</dt>
              <dd>{metrics.unknown_questions}</dd>
            </div>
            <div>
              <dt>Turnos sobre ruido</dt>
              <dd>{metrics.noise_question_turns}</dd>
            </div>
            <div>
              <dt>Tiempo imputado a ruido</dt>
              <dd>{time(metrics.noise_active_seconds)}</dd>
            </div>
          </dl>
          <p className="report-note">
            El tiempo de ruido incluye el turno completo, aunque mezcle temas.
          </p>
        </article>
        <article className="report-card">
          <h3>Tiempo y práctica</h3>
          <dl className="report-definition">
            <div>
              <dt>Tiempo activo final</dt>
              <dd>{time(metrics.active_seconds)}</dd>
            </div>
            <div>
              <dt>Hasta el último turno</dt>
              <dd>{time(metrics.confirmed_turn_seconds)}</dd>
            </div>
            <div>
              <dt>Práctica acumulada</dt>
              <dd>{time(metrics.practice_seconds)}</dd>
            </div>
            <div>
              <dt>Reintentos</dt>
              <dd>{metrics.rewind_count}</dd>
            </div>
          </dl>
          <p className="report-note">
            La práctica acumulada conserva los intentos descartados y excluye pausas técnicas y del
            coach.
          </p>
        </article>
      </div>
      <div className="report-metric-grid report-outcomes">
        <article className="report-card">
          <h3>Calidad de la reunión</h3>
          <p className="report-metric">
            {score(result.dimensions.find((item) => item.name === 'Meeting Quality')?.score)}
            <small> / 100</small>
          </p>
          <p>
            {metrics.meeting_qualified
              ? 'Reunión cualificada confirmada'
              : metrics.meeting_accepted
                ? 'Reunión aceptada, sin cualificación confirmada'
                : 'Sin reunión aceptada'}
          </p>
          <p className="report-note">
            {metrics.meeting_requested} solicitudes · {metrics.meeting_rejected} rechazos. Aceptada
            sin cualificar = 40; cualificada = 100.
          </p>
        </article>
        <article className="report-card">
          <h3>Extracción de información</h3>
          <p className="report-metric">
            {score(result.dimensions.find((item) => item.name === 'Information Extraction')?.score)}
            <small> / 100</small>
          </p>
          <p className="report-note">
            Crédito ponderado de las cuatro capas SPIN, según el peso y la procedencia de cada
            hecho.
          </p>
        </article>
        <article className="report-card">
          <h3>Quién expresa el dolor</h3>
          <p>{metrics.pain_speaker ? painLabels[metrics.pain_speaker] : 'No identificado'}</p>
          <p className="report-note">
            Prospecto = 100; atribución ambigua = 25; SDR o ausente = 0. La hipótesis inicial no
            confirma un dolor real.
          </p>
        </article>
      </div>
    </section>
  );
}

function OverallScore({ result }: { result: Result }) {
  return (
    <article className="report-overall">
      <span>Puntuación global</span>
      <strong>
        {score(result.overall)}
        <small> / 100</small>
      </strong>
      <p>Extracción 60 % · Reunión 25 % · Dolor 15 %</p>
      <span>
        Rúbrica {result.rubric_version} ·{' '}
        {result.metrics.assisted ? 'Práctica asistida' : 'Sin asistencia'}
      </span>
    </article>
  );
}

function SpinSummary({ result, compact = false }: { result: Result; compact?: boolean }) {
  const Title = compact ? 'h2' : 'h3';
  return (
    <article className={compact ? 'report-spin practice-report-spin' : 'report-card report-spin'}>
      <Title>Descubrimiento SPIN</Title>
      {result.spin.map((item) => (
        <div className="spin-score" key={item.layer}>
          <div>
            <span>{spinLabels[item.layer]}</span>
            <strong>{score(item.score)}</strong>
          </div>
          <meter
            min={0}
            max={100}
            value={item.score ?? 0}
            aria-label={`${spinLabels[item.layer]}: ${score(item.score)}`}
          />
          <small>
            {item.possible_weight
              ? `${item.discovered_weight} por preguntas · ${item.volunteered_weight} ofrecido · ${item.possible_weight} posible`
              : 'Sin hechos puntuables en esta capa'}
          </small>
        </div>
      ))}
    </article>
  );
}
