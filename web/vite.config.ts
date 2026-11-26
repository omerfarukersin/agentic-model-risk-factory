import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The API runs with `uv run mrf serve` on port 8000; the dev server forwards /api to it.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
