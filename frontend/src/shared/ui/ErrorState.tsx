import { CircleAlert } from 'lucide-react';

export function ErrorState({
  title,
  description,
  retry,
}: {
  title: string;
  description: string;
  retry?: () => void;
}) {
  return (
    <section className="error-state" role="alert">
      <CircleAlert aria-hidden="true" size={28} />
      <div>
        <h2>{title}</h2>
        <p>{description}</p>
        {retry && (
          <button type="button" className="secondary-button" onClick={retry}>
            Reintentar
          </button>
        )}
      </div>
    </section>
  );
}
