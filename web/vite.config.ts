import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  base: './',
  // Strictly serve ONLY whitelist V3 static data (NEVER copy legacy full-text web/public/data/)
  publicDir: 'public-v3',
  plugins: [react(), tailwindcss()],
  build: {
    target: 'es2022',
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 500,
  },
});
