import { NavLink } from 'react-router';
import { accountNavigation, primaryNavigation, type NavigationItem } from './navigation';
import { ManagementNavigation } from './Sidebar';

export function MobileNavigation({ management }: { management: NavigationItem[] }) {
  const items = [...primaryNavigation, accountNavigation];
  return (
    <nav className="mobile-navigation" aria-label="Navegación móvil">
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            to={item.path}
            key={item.path}
            className={({ isActive }) => 'mobile-nav-link' + (isActive ? ' is-active' : '')}
          >
            <Icon aria-hidden="true" size={20} strokeWidth={1.75} />
            <span>{item.label}</span>
          </NavLink>
        );
      })}
      <ManagementNavigation items={management} />
    </nav>
  );
}
