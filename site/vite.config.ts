import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// relative base so the static build works from any path (GitHub Pages, a subfolder, file server)
export default defineConfig({
  base: './',
  plugins: [react()],
})
