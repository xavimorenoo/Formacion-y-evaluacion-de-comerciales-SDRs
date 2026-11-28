import { NavLink } from 'react-router';
import { accountNavigation, primaryNavigation } from './navigation';

export function MobileNavigation() {
  const items = [...primaryNavigation.filter((item) => item.mobile), accountNavigation];
  return (
    <nav className="mobile-navigation" aria-label="Navegación móvil">
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            to={item.path}
            end={item.path === '/app'}
            key={item.path}
            className={({ isActive }) => 'mobile-nav-link' + (isActive ? ' is-active' : '')}
          >
            <Icon aria-hidden="true" size={21} strokeWidth={1.75} />
            <span>{item.mobileLabel ?? item.label}</span>
          </NavLink>
        );
      })}
    </nav>
  );
}
