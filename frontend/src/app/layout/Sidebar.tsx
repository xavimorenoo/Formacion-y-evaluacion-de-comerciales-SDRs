import { ChevronDown, SlidersHorizontal } from 'lucide-react';
import { NavLink, useLocation } from 'react-router';
import { Brand } from '../../shared/ui/Brand';
import { accountNavigation, primaryNavigation, type NavigationItem } from './navigation';
import { OrganizationSwitcher } from './TopBar';

function NavigationLink({ item }: { item: NavigationItem }) {
  const Icon = item.icon;
  const { pathname } = useLocation();
  const related =
    (item.path === '/app/training' && pathname.startsWith('/report/')) ||
    (item.path === '/app/history' && /^\/app\/(analytics|benchmarks)(\/|$)/.test(pathname));
  return (
    <NavLink
      to={item.path}
      className={({ isActive }) => 'nav-link' + (isActive || related ? ' is-active' : '')}
    >
      <Icon aria-hidden="true" size={20} strokeWidth={1.75} />
      <span>{item.label}</span>
    </NavLink>
  );
}

export function ManagementNavigation({ items }: { items: NavigationItem[] }) {
  const { pathname } = useLocation();
  if (!items.length) return null;
  return (
    <details
      className="management-navigation"
      open={items.some((item) => pathname.startsWith(item.path)) || undefined}
    >
      <summary className="nav-link">
        <SlidersHorizontal aria-hidden="true" size={20} strokeWidth={1.75} />
        <span>Gestión</span>
        <ChevronDown className="management-chevron" aria-hidden="true" size={16} />
      </summary>
      <div>
        {items.map((item) => (
          <NavigationLink item={item} key={item.path} />
        ))}
      </div>
    </details>
  );
}

export function Sidebar({ management }: { management: NavigationItem[] }) {
  return (
    <aside className="sidebar" aria-label="Navegación principal">
      <Brand to="/app" />
      <OrganizationSwitcher />
      <nav>
        {primaryNavigation.map((item) => (
          <NavigationLink item={item} key={item.path} />
        ))}
        <ManagementNavigation items={management} />
        <NavigationLink item={accountNavigation} />
      </nav>
    </aside>
  );
}
