import type { Dependency, ScenarioDraftUpdate } from './types';

export function validateDraft(draft: ScenarioDraftUpdate, generated = false): string[] {
  const issues: string[] = [];
  if (generated) {
    const scoring = draft.facts.filter((fact) => !fact.is_public && !fact.is_noise);
    const total = scoring.reduce((sum, fact) => sum + fact.weight, 0);
    for (const layer of ['SITUATION', 'PROBLEM', 'IMPLICATION', 'NEED_PAYOFF']) {
      const weight = scoring
        .filter((fact) => fact.spin_layer === layer)
        .reduce((sum, fact) => sum + fact.weight, 0);
      if (!total || weight / total < 0.1 || weight / total > 0.4) {
        issues.push('Cada capa SPIN debe aportar entre el 10 % y el 40 % del peso privado.');
        break;
      }
    }
    if (!draft.objections.length)
      issues.push('Añade al menos una objeción con respuesta y resolución.');
    if (draft.persona.name !== draft.public_brief.prospect_name)
      issues.push('El nombre del prospecto debe coincidir con su persona.');
  }
  const keys = draft.facts.map((fact) => fact.key);
  const keySet = new Set(keys);
  const duplicateKeys = keys.filter((key, index) => keys.indexOf(key) !== index);
  if (duplicateKeys.length) issues.push('Cada fact necesita una clave única.');
  if (!draft.facts.some((fact) => !fact.is_public && !fact.is_noise && fact.weight > 0)) {
    issues.push('Añade al menos un fact privado con puntuación.');
  }
  for (const fact of draft.facts) {
    const target = fact.contradicts_public_fact_key;
    if (
      target &&
      !draft.facts.some((candidate) => candidate.key === target && candidate.is_public)
    ) {
      issues.push(`La contradicción de ${fact.key} debe apuntar a un fact público.`);
    }
  }
  const pairs = new Set<string>();
  for (const dependency of draft.dependencies) {
    const pair = `${dependency.fact_key}\u0000${dependency.prerequisite_fact_key}`;
    if (pairs.has(pair)) issues.push('No repitas la misma dependencia.');
    pairs.add(pair);
    if (!keySet.has(dependency.fact_key) || !keySet.has(dependency.prerequisite_fact_key)) {
      issues.push('Todas las dependencias deben apuntar a facts existentes.');
    } else if (dependency.fact_key === dependency.prerequisite_fact_key) {
      issues.push('Un fact no puede depender de sí mismo.');
    }
  }
  const depth = dependencyDepth(keys, draft.dependencies);
  if (depth === null) issues.push('El grafo de facts contiene un ciclo.');
  else if (depth < draft.difficulty.required_discovery_depth) {
    issues.push(
      `El grafo debe alcanzar una profundidad de ${draft.difficulty.required_discovery_depth}.`,
    );
  }
  const noise = draft.facts.filter((fact) => fact.is_noise).length;
  if (noise > draft.difficulty.maximum_noise_facts) {
    issues.push('Hay más facts de ruido de los permitidos por la dificultad.');
  }
  const unlockable = draft.facts.filter(
    (fact) => !fact.is_public && fact.allowed_disclosure !== 'NEVER_DURING_CALL',
  ).length;
  if (unlockable < draft.difficulty.minimum_unlockable_facts) {
    issues.push(
      `La dificultad exige ${draft.difficulty.minimum_unlockable_facts} facts desbloqueables.`,
    );
  }
  if (draft.objections.length > draft.difficulty.maximum_objections) {
    issues.push('Hay más objeciones de las permitidas por la dificultad.');
  }
  const objectionCodes = draft.objections.map((item) => item.code);
  if (new Set(objectionCodes).size !== objectionCodes.length) {
    issues.push('Cada objeción necesita un código único.');
  }
  return [...new Set(issues)];
}

function dependencyDepth(keys: string[], dependencies: Dependency[]): number | null {
  const edges = new Map(keys.map((key) => [key, [] as string[]]));
  for (const dependency of dependencies) {
    if (edges.has(dependency.fact_key) && edges.has(dependency.prerequisite_fact_key)) {
      edges.get(dependency.fact_key)?.push(dependency.prerequisite_fact_key);
    }
  }
  const visiting = new Set<string>();
  const depths = new Map<string, number>();
  function visit(key: string): number | null {
    if (visiting.has(key)) return null;
    const known = depths.get(key);
    if (known !== undefined) return known;
    visiting.add(key);
    let depth = 1;
    for (const parent of edges.get(key) ?? []) {
      const parentDepth = visit(parent);
      if (parentDepth === null) return null;
      depth = Math.max(depth, parentDepth + 1);
    }
    visiting.delete(key);
    depths.set(key, depth);
    return depth;
  }
  let maximum = 0;
  for (const key of keys) {
    const depth = visit(key);
    if (depth === null) return null;
    maximum = Math.max(maximum, depth);
  }
  return maximum;
}
