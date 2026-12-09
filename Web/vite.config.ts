import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

export default defineConfig({
  plugins: [svelte()],
  // 旧插件允许把 static_url_path 设成 /assets，前端产物换用独立前缀，避免占路。
  base: '/web-assets/',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    target: 'es2022',
  },
  server: {
    // 开发时前端由 Vite 提供并热更新，接口转发给本机宿主。
    proxy: {
      '/api': `http://127.0.0.1:${process.env.PZHUTOOLS_PORT ?? 8768}`,
    },
  },
});
