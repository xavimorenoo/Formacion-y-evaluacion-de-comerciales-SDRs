import { Component, type ReactNode } from 'react';

interface State {
  failed: boolean;
}

export class AppErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch() {
    // The UI remains safe; a remote error adapter can be connected in its checkpoint.
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="fatal-error">
        <a className="brand" href="/" aria-label="Pein, inicio">
          pein<span aria-hidden="true">.</span>
        </a>
        <main>
          <h1>Pein necesita volver a empezar.</h1>
          <p>Se ha producido un error inesperado en esta pantalla.</p>
          <button type="button" onClick={() => window.location.reload()}>
            Recargar aplicación
          </button>
        </main>
      </div>
    );
  }
}
