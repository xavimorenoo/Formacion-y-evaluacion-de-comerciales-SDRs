import { Link } from 'react-router';

export function Brand({ to = '/' }: { to?: string }) {
  return (
    <Link className="brand" to={to} aria-label="Pein, inicio">
      pein<span aria-hidden="true">.</span>
    </Link>
  );
}
