import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 开发：npm run dev（5173），/api 代理到本机 FastAPI（8787）
// 交付：npm run build 产出 dist/，由 FastAPI 在 8787 单端口托管
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8787',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
