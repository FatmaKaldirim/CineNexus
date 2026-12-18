import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:4173'
const local = process.env.CINENEXUS_FRONTEND_TEST === '1'

export default defineConfig({
  testDir: 'tests',
  testMatch: local ? 'local.spec.js' : 'offline.spec.js',
  workers: 1,
  timeout: local ? 90000 : 25000,
  outputDir: '.cache/playwright',
  reporter: 'list',
  use: {
    baseURL, channel: 'chrome', serviceWorkers: 'block',
    actionTimeout: local ? 15000 : 5000, navigationTimeout: 8000,
    launchOptions: { args: ['--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding'] },
  },
  webServer: { command: 'npm run preview -- --port 4173', url: baseURL, reuseExistingServer: false },
})
