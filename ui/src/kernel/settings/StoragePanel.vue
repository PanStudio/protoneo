<script setup lang="ts">
// Settings › Storage: local data directory, SQLite + artifact store facts,
// model discovery cache and access boundary.
import { computed } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import { useToastsStore } from '../stores/toasts'
import PButton from '../ui/PButton.vue'

const settings = useSettingsStore()
const system = useSystemStore()
const toasts = useToastsStore()

const cachedProviders = computed(() => {
  const d = settings.raw.discovered_models
  return typeof d === 'object' && d !== null && !Array.isArray(d) ? Object.keys(d).length : 0
})

async function refreshCache(): Promise<void> {
  try {
    await system.discover()
    await settings.load()
    toasts.push(`Refreshed discovery cache (${system.catalog.length} models)`, 'ok')
  } catch (cause) {
    toasts.push(cause instanceof ApiError ? cause.message : String(cause), 'bad')
  }
}
</script>

<template>
  <section class="storage" aria-labelledby="storage-h">
    <div class="pn-section-rule">
      <h2 id="storage-h">Storage and access</h2>
      <p class="pn-muted sub">All state stays on this machine unless a lineup routes a turn to an external model provider.</p>
    </div>

    <table class="pn-table pn-table--stack">
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col">Value</th>
          <th scope="col">Detail</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td data-label="Item"><b>Data directory</b></td>
          <td data-label="Value" class="pn-mono">$PROTONEO_HOME</td>
          <td data-label="Detail" class="pn-muted">Holds settings, lineup profiles, the startup token, the SQLite database and content-addressed artifacts.</td>
        </tr>
        <tr>
          <td data-label="Item"><b>Database and artifacts</b></td>
          <td data-label="Value" class="pn-mono">SQLite (WAL)</td>
          <td data-label="Detail" class="pn-muted">Sources, runs, append-only ledgers, captured cassettes and exported reports are persisted locally.</td>
        </tr>
        <tr>
          <td data-label="Item"><b>Model discovery cache</b></td>
          <td data-label="Value" class="pn-mono pn-num">{{ system.catalog.length }} models ({{ cachedProviders }} {{ cachedProviders === 1 ? 'source' : 'sources' }})</td>
          <td data-label="Detail" class="cache-cell">
            <span class="pn-muted">Cached in <code class="pn-mono">settings.json</code>; updated on demand when you probe endpoints.</span>
            <PButton size="sm" :loading="system.discovering" @click="refreshCache">Refresh cache</PButton>
          </td>
        </tr>
        <tr>
          <td data-label="Item"><b>Network boundary</b></td>
          <td data-label="Value" class="pn-mono">Loopback + token</td>
          <td data-label="Detail" class="pn-muted">Binds to <code class="pn-mono">127.0.0.1</code> unless started with <code class="pn-mono">--allow-remote</code>. Every request requires the startup token or session cookie; secrets remain masked.</td>
        </tr>
        <tr v-if="system.health?.version">
          <td data-label="Item"><b>Engine version</b></td>
          <td data-label="Value" class="pn-mono">{{ system.health.version }}</td>
          <td data-label="Detail" class="pn-muted">Running kernel build on this server.</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.storage {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

h2 {
  font-size: var(--pn-text-lg);
}

.sub {
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-sm);
}

.cache-cell {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
}
</style>
