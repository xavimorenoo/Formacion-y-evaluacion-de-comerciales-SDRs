import { readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';

const publicAssets = new Set([
  'apple-touch-icon-180x180.png',
  'favicon.ico',
  'favicon.svg',
  'maskable-icon-512x512.png',
  'pwa-192x192.png',
  'pwa-512x512.png',
  'pwa-64x64.png',
  'pwa-source.svg',
]);

export default defineConfig(({ mode }) => {
  const envDirectory = fileURLToPath(new URL('../', import.meta.url));
  const publicDirectory = fileURLToPath(new URL('./public', import.meta.url));
  const unexpectedAsset = readdirSync(publicDirectory, { withFileTypes: true }).some(
    (entry) => !entry.isFile() || !publicAssets.has(entry.name),
  );
  if (unexpectedAsset) {
    throw new Error('Pein found an unreviewed entry in frontend/public.');
  }
  const environment = loadEnv(mode, envDirectory, 'PEIN_API_PROXY_TARGET');

  return {
    plugins: [
      react(),
      VitePWA({
        registerType: 'prompt',
        includeAssets: ['favicon.svg', 'apple-touch-icon-180x180.png'],
        manifest: {
          id: '/',
          name: 'Pein',
          short_name: 'Pein',
          description: 'Formación y evaluación comercial mediante simulaciones.',
          lang: 'es',
          start_url: '/',
          scope: '/',
          display: 'standalone',
          background_color: '#f6f8f7',
          theme_color: '#0f3d31',
          icons: [
            {
              src: 'pwa-192x192.png',
              sizes: '192x192',
              type: 'image/png',
            },
            {
              src: 'pwa-512x512.png',
              sizes: '512x512',
              type: 'image/png',
            },
            {
              src: 'maskable-icon-512x512.png',
              sizes: '512x512',
              type: 'image/png',
              purpose: 'maskable',
            },
          ],
        },
        workbox: {
          cacheId: 'pein-public',
          globPatterns: ['**/*.{js,css,html,ico,png,svg,woff2,webmanifest}'],
          navigateFallback: '/index.html',
          navigateFallbackDenylist: [/^\/(?:api|v1|auth|rest|storage|functions|graphql)(?:\/|$)/],
          cleanupOutdatedCaches: true,
          runtimeCaching: [],
          skipWaiting: false,
          clientsClaim: false,
        },
        devOptions: {
          enabled: true,
          navigateFallback: '/index.html',
        },
      }),
    ],
    envDir: envDirectory,
    publicDir: publicDirectory,
    server: {
      proxy: {
        '/api': {
          target: environment.PEIN_API_PROXY_TARGET ?? 'http://127.0.0.1:8000',
          changeOrigin: true,
          ws: true,
          rewrite: (requestPath) => requestPath.replace(/^\/api(?=\/|$)/, ''),
        },
      },
    },
  };
});
