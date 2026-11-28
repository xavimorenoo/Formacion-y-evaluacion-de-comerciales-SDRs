import type { components } from '../../shared/api/schema';

export type Team = components['schemas']['TeamDashboard'];
export type Detail = components['schemas']['SdrDetail'];
export type TeamSeries = components['schemas']['TeamSeries'];
export type Assignment = components['schemas']['AssignmentView'];
export const teamReportUrl = (organization: string, participant: string, simulation: string) =>
  `/team-report/${organization}/${participant}/${simulation}`;
