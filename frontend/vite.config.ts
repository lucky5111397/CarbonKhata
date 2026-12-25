import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: [
        'favicon.ico',
        'favicon.png',
        'favicon.svg',
        'carbonkhata-logo.png',
        'carbonkhata-logo.svg',
        'carbonkhata-mark.svg',
        'apple-touch-icon.png',
      ],
      manifest: {
        name: 'CarbonKhata — MSME Carbon Accounting & Decision Support',
        short_name: 'CarbonKhata',
        description:
          'Evidence-backed carbon accounting and financial decision-support workspace for MSME suppliers.',
        theme_color: '#005F4B',
        background_color: '#F7F7F2',
        display: 'standalone',
        orientation: 'portrait-primary',
        start_url: '/',
        icons: [
          {
            src: 'pwa-192x192.png',
            sizes: '192x192',
            type: 'image/png',
          },
          {
            src: 'pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
          },
          {
            src: 'pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any maskable',
          },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}'],
        cleanupOutdatedCaches: true,
        navigateFallbackDenylist: [
          /^\/api\//,
          /^\/api$/,
          /^\/docs(\/|$)/,
          /^\/redoc(\/|$)/,
          /^\/openapi\.json$/,
        ],
        runtimeCaching: [
          {
            // Never cache API, auth, private documents, downloads, or reports
            urlPattern: ({ url }) =>
              url.pathname.startsWith('/api/') ||
              url.pathname === '/api' ||
              /\/(documents|reports|exports|download|auth|ledger|orgs|planning|factors|chat)(\/|$)/i.test(
                url.pathname
              ),
            handler: 'NetworkOnly',
          },
        ],
      },
    }),
  ],
  build: {
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/recharts') || id.includes('node_modules/d3-')) {
            return 'vendor-charts'
          }
          if (id.includes('node_modules/jspdf-autotable')) {
            return 'vendor-pdf-table'
          }
          if (id.includes('node_modules/jspdf') || id.includes('node_modules/html2canvas')) {
            return 'vendor-pdf'
          }
          return undefined
        },
      },
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    watch: {
      usePolling: true,
      interval: 1000,
      ignored: ['**/dist/**', '**/.git/**'],
    },
  },
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
})
