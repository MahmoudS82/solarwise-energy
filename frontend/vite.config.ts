import { defineConfig, loadEnv } from 'vite';
import { fileURLToPath } from 'node:url';
import { demoAssets } from './scripts/demo-assets.mjs';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '..', '');
  const demo = env.VITE_DEMO_MODE === 'true';
  return {
    publicDir: false,
    plugins: demo ? [{name:'verified-demo-assets', generateBundle() {
      for (const asset of demoAssets(fileURLToPath(new URL('.',import.meta.url)))) {
        this.emitFile({type:'asset',fileName:asset.name,source:asset.bytes});
      }
    }}] : [],
    // Load only public map settings from the repository-root example/.env.
    define: { 'import.meta.env.VITE_MAP_TILE_URL': JSON.stringify(env.VITE_MAP_TILE_URL || ''), 'import.meta.env.VITE_DEMO_MODE': JSON.stringify(demo?'true':'false') },
    server: { port: 5173, strictPort: true, proxy: demo ? undefined : { '/api': env.API_PROXY_TARGET || 'http://127.0.0.1:8000' } },
    preview: { port: 4173, strictPort: true, proxy: demo ? undefined : { '/api': env.API_PROXY_TARGET || 'http://127.0.0.1:8000' } },
  };
});
