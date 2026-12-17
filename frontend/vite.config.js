import { createLogger, defineConfig } from 'vite'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'

// Keep the API target on loopback. Suppress raw query strings on proxy errors.
const proxy = { '/api/v1/': 'http://127.0.0.1:8000' }
const logger = createLogger()
const logError = logger.error.bind(logger)
logger.error = (message, options) => {
  if (message.includes('proxy error')) logError('Yerel katalog bağlantısı kurulamadı.')
  else logError(message, options)
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  customLogger: logger,
  server: { host: '127.0.0.1', strictPort: true, proxy },
  preview: { host: '127.0.0.1', strictPort: true, proxy },
})
