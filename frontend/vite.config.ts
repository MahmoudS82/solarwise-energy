import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '..', '');
  return {
    // Load only public map settings from the repository-root example/.env.
    define: { 'import.meta.env.VITE_MAP_TILE_URL': JSON.stringify(env.VITE_MAP_TILE_URL || '') },
    server: { port: 5173, strictPort: true, proxy: { '/api': env.API_PROXY_TARGET || 'http://127.0.0.1:8000' } },
    preview: { port: 4173, strictPort: true, proxy: { '/api': env.API_PROXY_TARGET || 'http://127.0.0.1:8000' } },
  };
});
