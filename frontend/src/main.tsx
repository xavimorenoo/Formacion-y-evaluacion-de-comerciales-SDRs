import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './app/App';
import './shared/styles/base.css';
import './shared/pwa/pwa.css';

const root = document.getElementById('root');
if (root === null) throw new Error('No se encuentra el elemento raíz de Pein.');

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
