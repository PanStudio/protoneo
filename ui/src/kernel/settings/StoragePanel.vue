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
    <div class="pn-section-head">
      <div>
        <h2 id="storage-h">Storage and access</h2>
        <p>All state stays on this machine unless a lineup routes a turn to an external model provider.</p>
      </div>
    </div>

    <dl class="facts">
      <div class="fact pn-card">
        <dt>Data directory</dt>
        <dd class="pn-mono value">$PROTONEO_HOME</dd>
        <dd class="detail">Holds settings, lineup profiles, the startup token, the SQLite database and content-addressed artifacts.</dd>
      </div>
      <div class="fact pn-card">
        <dt>Database and artifacts</dt>
        <dd class="pn-mono value">SQLite (WAL)</dd>
        <dd class="detail">Sources, runs, append-only ledgers, captured cassettes and exported reports are persisted locally.</dd>
      </div>
      <div class="fact pn-card">
        <dt>Model discovery cache</dt>
        <dd class="pn-mono pn-num value">{{ system.catalog.length }} models ({{ cachedProviders }} {{ cachedProviders === 1 ? 'source' : 'sources' }})</dd>
        <dd class="detail">Cached in <code class="pn-mono">settings.json</code>; updated on demand when you probe endpoints.</dd>
        <dd class="act"><PButton size="sm" icon="refresh" :loading="system.discovering" @click="refreshCache">Refresh cache</PButton></dd>
      </div>
      <div class="fact pn-card">
        <dt>Network boundary</dt>
        <dd class="pn-mono value">Loopback + token</dd>
        <dd class="detail">Binds to <code class="pn-mono">127.0.0.1</code> unless started with <code class="pn-mono">--allow-remote</code>. Every request requires the startup token or session cookie; secrets remain masked.</dd>
      </div>
      <div v-if="system.health?.version" class="fact pn-card">
        <dt>Engine version</dt>
        <dd class="pn-mono value">{{ system.health.version }}</dd>
        <dd class="detail">Running kernel build on this server.</dd>
      </div>
    </dl>
  </section>
</template>

<style scoped>
.storage {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.facts {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: var(--pn-space-3);
  margin: 0;
}

.fact {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding: var(--pn-space-4);
}

dt {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 550;
  font-stretch: 92%;
}

dd {
  margin: 0;
}

.storage .fact .value {
  font-size: var(--pn-text-sm);
  font-weight: 500;
  color: var(--pn-text);
}

.detail {
  flex: 1;
  color: var(--pn-text-muted);
  font-size: 13px;
  line-height: 1.45;
}

.act {
  margin-top: var(--pn-space-2);
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-border);
}
</style>
