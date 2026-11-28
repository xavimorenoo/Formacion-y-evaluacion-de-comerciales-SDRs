import { useState, type FormEvent } from 'react';
import type { Dashboard, Filters } from './types';

export function DashboardFilters({
  filters,
  scenarios,
  apply,
  searchText,
  label = 'Filtrar mis prácticas',
  className = '',
}: {
  filters: Filters;
  scenarios: Dashboard['scenarios'];
  apply: (values: URLSearchParams) => void;
  searchText?: string;
  label?: string;
  className?: string;
}) {
  const [scenario, setScenario] = useState(filters.scenario);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next = new URLSearchParams({
      from: String(data.get('from')),
      to: String(data.get('to')),
      scenario: String(data.get('scenario')),
      assistance: String(data.get('assistance')),
    });
    if (searchText !== undefined) next.set('search', String(data.get('search')));
    apply(next);
  }
  return (
    <form className={`dashboard-filters ${className}`} aria-label={label} onSubmit={submit}>
      {searchText !== undefined ? (
        <label>
          Nombre del SDR
          <input name="search" type="search" maxLength={100} defaultValue={searchText} />
        </label>
      ) : null}
      <label>
        Desde <input type="date" name="from" defaultValue={filters.from} required />
      </label>
      <label>
        Hasta <input type="date" name="to" defaultValue={filters.to} required />
      </label>
      <label>
        Escenario
        <select
          name="scenario"
          aria-label="Escenario"
          value={scenario}
          onChange={(event) => setScenario(event.target.value)}
        >
          <option value="">
            {label === 'Filtrar mis prácticas' ? 'Todos mis escenarios' : 'Todos los escenarios'}
          </option>
          {scenarios.map((item) => (
            <option value={item.id} key={item.id}>
              {item.title}
            </option>
          ))}
        </select>
      </label>
      <label>
        Práctica
        <select name="assistance" aria-label="Práctica" defaultValue={filters.assistance}>
          <option value="ALL">Todas las prácticas</option>
          <option value="UNASSISTED">Evaluadas sin asistencia</option>
          <option value="ASSISTED">Evaluadas con asistencia</option>
        </select>
      </label>
      <button type="submit">Aplicar filtros</button>
      <button className="text-button" type="button" onClick={() => apply(new URLSearchParams())}>
        Restablecer
      </button>
    </form>
  );
}
