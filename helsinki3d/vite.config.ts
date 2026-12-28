import { defineConfig } from 'vitest/config'

export default defineConfig({
  base: './', // works in any folder of any host
  build: { target: 'es2023', chunkSizeWarningLimit: 6000 }, // nearly all of it is Cesium
  preview: { port: 4173, strictPort: true },
  test: { include: ['tests/unit/**/*.test.ts'] },
})
