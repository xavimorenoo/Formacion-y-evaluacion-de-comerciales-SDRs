import {
  BarChart3,
  BookOpenText,
  Library,
  Play,
  UserRound,
  UsersRound,
  type LucideIcon,
} from 'lucide-react';

export interface NavigationItem {
  label: string;
  path: string;
  icon: LucideIcon;
}

export const primaryNavigation: NavigationItem[] = [
  { label: 'Entrenar', path: '/app/training', icon: Play },
  { label: 'Mi progreso', path: '/app/history', icon: BarChart3 },
  { label: 'Biblioteca', path: '/app/learning', icon: BookOpenText },
];

export const managementNavigation = [
  { label: 'Escenarios', path: '/app/scenarios', icon: Library, permission: 'scenario.manage' },
  { label: 'Equipo', path: '/app/team', icon: UsersRound, permission: 'analytics.read_team' },
  { label: 'Selección', path: '/app/hiring', icon: UsersRound, permission: 'hiring.manage' },
];

export const accountNavigation: NavigationItem = {
  label: 'Cuenta',
  path: '/app/account',
  icon: UserRound,
};
