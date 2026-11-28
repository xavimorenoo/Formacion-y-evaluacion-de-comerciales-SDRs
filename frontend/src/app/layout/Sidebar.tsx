import { LogOut } from 'lucide-react';
import { NavLink } from 'react-router';
import { Brand } from '../../shared/ui/Brand';
import { accountNavigation, primaryNavigation, type NavigationItem } from './navigation';

function NavigationLink({ item }: { item: NavigationItem }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.path}
      end={item.path === '/app'}
      className={({ isActive }) => 'nav-link' + (isActive ? ' is-active' : '')}
    >
      <Icon aria-hidden="true" size={20} strokeWidth={1.75} />
      <span>{item.label}</span>
    </NavLink>
  );
}

export function Sidebar({ logout }: { logout: () => void }) {
  return (
    <aside className="sidebar" aria-label="Navegación principal">
      <Brand to="/app" />
      <nav>
        {primaryNavigation.map((item) => (
          <NavigationLink item={item} key={item.path} />
        ))}
      </nav>
      <div className="sidebar-footer">
        <NavigationLink item={accountNavigation} />
        <button type="button" className="nav-link logout-link" onClick={logout}>
          <LogOut aria-hidden="true" size={20} strokeWidth={1.75} />
          <span>Cerrar sesión</span>
        </button>
      </div>
    </aside>
  );
}
