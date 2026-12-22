// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // In development the API runs on :8000; in production nginx proxies /api.
    proxy: { '/api': 'http://localhost:8000' },
  },
  build: { sourcemap: false },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.spec.ts'],
  },
})
