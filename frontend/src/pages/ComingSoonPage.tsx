import type { LucideIcon } from 'lucide-react';
import { EmptyState } from '../shared/ui/EmptyState';

export function ComingSoonPage({
  title,
  description,
  icon,
}: {
  title: string;
  description: string;
  icon: LucideIcon;
}) {
  return (
    <>
      <title>Pein · {title}</title>
      <header className="content-heading compact-heading">
        <h1>{title}</h1>
        <p>{description}</p>
      </header>
      <EmptyState
        icon={icon}
        title="Esta área todavía no tiene contenido"
        description="La estructura está preparada. La funcionalidad llegará en su checkpoint correspondiente."
      />
    </>
  );
}
