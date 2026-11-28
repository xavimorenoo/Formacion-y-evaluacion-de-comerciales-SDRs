import {
  BarChart3,
  BookOpenText,
  History,
  Home,
  Library,
  UserRound,
  UsersRound,
  type LucideIcon,
} from 'lucide-react';

export interface NavigationItem {
  label: string;
  mobileLabel?: string;
  path: string;
  icon: LucideIcon;
  mobile?: boolean;
}

export const primaryNavigation: NavigationItem[] = [
  { label: 'Inicio', path: '/app', icon: Home, mobile: true },
  {
    label: 'Entrenamiento',
    mobileLabel: 'Entrenar',
    path: '/app/training',
    icon: BookOpenText,
    mobile: true,
  },
  { label: 'Escenarios', path: '/app/scenarios', icon: Library, mobile: true },
  { label: 'Historial', path: '/app/history', icon: History, mobile: true },
  { label: 'Analítica', path: '/app/analytics', icon: BarChart3 },
  { label: 'Equipo', path: '/app/team', icon: UsersRound },
  { label: 'Biblioteca', path: '/app/learning', icon: BookOpenText },
];

export const accountNavigation: NavigationItem = {
  label: 'Cuenta',
  path: '/app/account',
  icon: UserRound,
  mobile: true,
};
