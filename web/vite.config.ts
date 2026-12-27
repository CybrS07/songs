import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// `npm run dev` -> http://localhost:5173 (talks to Flask on :5000)
// `npm run build` -> writes into the Python package so `uv run songs` serves it
export default defineConfig({
  base: '/SongD/',
  plugins: [react()],
  build: { outDir: '../src/songs/static', emptyOutDir: true },
  server: {
    proxy: {
      '/SongD/api': 'http://127.0.0.1:5000',
      '/SongD/privacy': 'http://127.0.0.1:5000',
    },
  },
})
