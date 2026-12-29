import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'tests/e2e',
  timeout: 300_000,
  expect: { timeout: 45_000 }, // a frame can take seconds there, and the page answers between frames
  workers: 1,
  use: {
    baseURL: 'http://localhost:4173',
    viewport: { width: 900, height: 600 },
    // no graphics card on a CI machine: WebGL in software
    launchOptions: { args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] },
  },
  webServer: { command: 'npm run preview', url: 'http://localhost:4173', reuseExistingServer: !process.env.CI },
})
