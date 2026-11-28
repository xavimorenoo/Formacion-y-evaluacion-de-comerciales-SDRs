import { createBrowserRouter, Navigate } from 'react-router';
import { NotFoundPage } from '../pages/NotFoundPage';
import { StatusPage } from '../pages/StatusPage';
import { RouteErrorPage } from '../shared/errors/RouteErrorPage';
import { LoadingState } from '../shared/ui/LoadingState';
import { InstallPage } from '../shared/pwa/InstallPage';
import { OfflinePage } from '../shared/pwa/OfflinePage';
import { AccessFrame } from './layout/AccessFrame';
import { AppShell } from './layout/AppShell';
import { EntryPage } from './EntryPage';
import { RootFrame } from './RootFrame';

export const router = createBrowserRouter([
  {
    element: <RootFrame />,
    errorElement: <RouteErrorPage />,
    hydrateFallbackElement: (
      <main className="auth-bootstrap">
        <LoadingState label="Abriendo Pein…" />
      </main>
    ),
    children: [
      { path: '/install', element: <InstallPage /> },
      { path: '/offline', element: <OfflinePage /> },
      { path: '/status', element: <StatusPage />, errorElement: <RouteErrorPage /> },
      {
        lazy: async () => ({
          Component: (await import('../features/auth/AuthLayout')).AuthLayout,
        }),
        errorElement: <RouteErrorPage />,
        children: [
          { path: '/', element: <EntryPage /> },
          {
            element: <AccessFrame />,
            children: [
              {
                path: '/login',
                lazy: async () => ({
                  Component: (await import('../features/auth/LoginPage')).LoginPage,
                }),
              },
            ],
          },
          { path: '/account', element: <Navigate to="/app/account" replace /> },
          {
            path: '/replay/:organizationId/:replayId',
            lazy: async () => ({
              Component: (await import('../features/learning/ReplayPage')).ReplayPage,
            }),
          },
          {
            path: '/invitation',
            lazy: async () => ({
              Component: (await import('../features/hiring/InvitationPage')).InvitationPage,
            }),
          },
          {
            path: '/candidate',
            lazy: async () => ({
              Component: (await import('../features/hiring/CandidatePage')).CandidatePage,
            }),
          },
          {
            path: '/candidate-call/:organizationId/:assessmentId/:simulationId',
            lazy: async () => ({
              Component: (await import('../features/simulations/SimulationPage')).SimulationPage,
            }),
          },
          {
            path: '/hiring-report/:organizationId/:assessmentId/:simulationId',
            lazy: async () => ({
              Component: (await import('../features/reports/ReportPage')).ReportPage,
            }),
          },
          {
            path: '/candidate-report/:organizationId/:assessmentId/:simulationId',
            lazy: async () => ({
              Component: (await import('../features/reports/ReportPage')).ReportPage,
            }),
          },
          {
            path: '/report/:organizationId/:simulationId',
            lazy: async () => ({
              Component: (await import('../features/reports/ReportPage')).ReportPage,
            }),
          },
          {
            path: '/team-report/:organizationId/:participantId/:simulationId',
            lazy: async () => ({
              Component: (await import('../features/reports/ReportPage')).ReportPage,
            }),
          },
          {
            path: '/simulation/:organizationId/:simulationId',
            lazy: async () => ({
              Component: (await import('../features/simulations/SimulationPage')).SimulationPage,
            }),
          },
          {
            path: '/app',
            element: <AppShell />,
            children: [
              {
                path: 'benchmarks/:versionId?',
                lazy: async () => ({
                  Component: (await import('../features/benchmarks/BenchmarkPage')).BenchmarkPage,
                }),
              },
              {
                index: true,
                lazy: async () => ({
                  Component: (await import('../features/dashboard/HomePage')).HomePage,
                }),
              },
              {
                path: 'learning',
                lazy: async () => ({
                  Component: (await import('../features/learning/LearningPage')).LearningPage,
                }),
              },
              {
                path: 'training',
                lazy: async () => ({
                  Component: (await import('../features/simulations/TrainingPage')).TrainingPage,
                }),
              },
              {
                path: 'training/:scenarioId',
                lazy: async () => ({
                  Component: (await import('../features/simulations/BriefingPage')).BriefingPage,
                }),
              },
              {
                path: 'scenarios',
                lazy: async () => ({
                  Component: (await import('../features/scenarios/ScenariosPage')).ScenariosPage,
                }),
              },
              {
                path: 'scenarios/:scenarioId',
                lazy: async () => ({
                  Component: (await import('../features/scenarios/ScenarioBuilderPage'))
                    .ScenarioBuilderPage,
                }),
              },
              {
                path: 'scenarios/generate',
                lazy: async () => ({
                  Component: (await import('../features/scenarios/ScenarioGeneratorPage'))
                    .ScenarioGeneratorPage,
                }),
              },
              {
                path: 'history',
                lazy: async () => ({
                  Component: (await import('../features/dashboard/DashboardPage')).DashboardPage,
                }),
              },
              {
                path: 'analytics',
                lazy: async () => ({
                  Component: (await import('../features/dashboard/DashboardPage')).DashboardPage,
                }),
              },
              {
                path: 'team',
                lazy: async () => ({
                  Component: (await import('../features/team/TeamPage')).TeamPage,
                }),
              },
              {
                path: 'team/:participantId',
                lazy: async () => ({
                  Component: (await import('../features/team/TeamPage')).TeamPage,
                }),
              },
              {
                path: 'account',
                lazy: async () => ({
                  Component: (await import('../features/account/AccountPage')).AccountPage,
                }),
              },
              {
                path: 'hiring',
                lazy: async () => ({
                  Component: (await import('../features/hiring/HiringPage')).HiringPage,
                }),
              },
              { path: '*', element: <NotFoundPage /> },
            ],
          },
        ],
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
