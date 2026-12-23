import { tanstackStart } from '@tanstack/react-start/plugin/vite';
import react from '@vitejs/plugin-react';
import { nitro } from 'nitro/vite';
import { visualizer } from 'rollup-plugin-visualizer';
import { defineConfig } from 'vite';
import checker from 'vite-plugin-checker';

export default defineConfig({
  plugins: [
    tanstackStart(),
    react(),
    checker({
      typescript: true,
      eslint: {
        lintCommand: 'eslint "./src/**/*.{ts,tsx}"',
      },
    }),
    nitro({
      preset: 'node-server',
    }),
  ],
  environments: {
    client: {
      build: {
        rolldownOptions: {
          plugins: [
            visualizer({
              filename: 'reports/client.html',
              template: 'treemap',
              gzipSize: true,
              brotliSize: true,
              open: false,
            }),
          ],
        },
      },
    },
    ssr: {
      build: {
        rolldownOptions: {
          plugins: [
            visualizer({
              filename: 'reports/ssr.html',
              template: 'treemap',
              gzipSize: true,
              brotliSize: true,
              open: false,
            }),
          ],
        },
      },
    },
    nitro: {
      build: {
        rolldownOptions: {
          plugins: [
            visualizer({
              filename: 'reports/nitro.html',
              template: 'treemap',
              gzipSize: true,
              brotliSize: true,
              open: false,
            }),
          ],
        },
      },
    },
  },
});
