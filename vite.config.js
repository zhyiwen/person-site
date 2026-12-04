import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 10070,
    strictPort: true, // 端口被占用时直接报错，不自动换端口
  },
  preview: {
    port: 10070,
    strictPort: true,
  },
})
