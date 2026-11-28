import { z } from 'zod';

export const readinessSchema = z
  .object({
    status: z.enum(['ready', 'not_ready']),
    checks: z.array(z.object({ name: z.string().min(1), ready: z.boolean() })),
  })
  .refine(
    (report) =>
      (report.status === 'ready') ===
      (report.checks.length > 0 && report.checks.every((check) => check.ready)),
    'El estado no coincide con las comprobaciones recibidas.',
  );

export type Readiness = z.infer<typeof readinessSchema>;
