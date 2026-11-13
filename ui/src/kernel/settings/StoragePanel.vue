<script setup lang="ts">
// Settings › Storage: where your work is kept, the model discovery cache, and
// who can reach the server. Facts as ruled rows: a name, the value, and one
// line on what it means for you.
import { computed } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import { useToastsStore } from '../stores/toasts'
import PButton from '../ui/PButton.vue'
import CopyCommand from './CopyCommand.vue'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'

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
    toasts.push(`Refreshed the model list (${system.catalog.length} models)`, 'ok')
  } catch (cause) {
    toasts.push(cause instanceof ApiError ? cause.message : String(cause), 'bad')
  }
}
</script>

<template>
  <section class="set-panel" aria-labelledby="set-storage-h">
    <SettingsHead section="storage">
      <template v-if="system.health?.version" #meta><span>Engine <span class="pn-mono">{{ system.health.version }}</span></span></template>
    </SettingsHead>

    <SettingsGroup title="Where your work is kept" lede="Everything stays on this machine unless a lineup routes a seat to a cloud model.">
      <dl class="pn-rows facts">
        <div class="fact">
          <dt>Data folder</dt>
          <dd class="value">On this machine</dd>
          <dd class="say">
            Settings, lineup files, the startup token, the database and every stored file. To see where it is, run:
            <CopyCommand class="cmd" command="protoneo data" />
          </dd>
        </div>
        <div class="fact">
          <dt>Database and files</dt>
          <dd class="value pn-mono">SQLite (WAL)</dd>
          <dd class="say">Sources, runs, their append-only records, recorded model answers and exported reports.</dd>
        </div>
        <div class="fact">
          <dt>Model list</dt>
          <dd class="value pn-num">{{ system.catalog.length }} models from {{ cachedProviders }} {{ cachedProviders === 1 ? 'place' : 'places' }}</dd>
          <dd class="say">
            Kept in <code class="pn-mono">settings.json</code> and refreshed only when you ask.
            <PButton size="sm" variant="ghost" icon="refresh" :loading="system.discovering" @click="refreshCache">Refresh now</PButton>
          </dd>
        </div>
      </dl>
    </SettingsGroup>

    <SettingsGroup title="Who can reach it" lede="The server answers this machine only, and only with the token it printed at start.">
      <dl class="pn-rows facts">
        <div class="fact">
          <dt>Network</dt>
          <dd class="value pn-mono">127.0.0.1</dd>
          <dd class="say">Other machines cannot reach it unless the server starts with <code class="pn-mono">--allow-remote</code>.</dd>
        </div>
        <div class="fact">
          <dt>Access</dt>
          <dd class="value">Startup token or session</dd>
          <dd class="say">Every request carries one. Keys and secrets stay masked in this browser.</dd>
        </div>
      </dl>
    </SettingsGroup>
  </section>
</template>

<style scoped>
.facts {
  margin: 0;
}

.fact {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr);
  gap: 2px var(--pn-space-5);
  align-items: baseline;
  padding: var(--pn-space-4) 0;
}

dt {
  grid-row: span 2;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

dd {
  margin: 0;
  min-width: 0;
}

.value {
  color: var(--pn-text);
  font-weight: 550;
}

/* Prose, not a flex row: a flex row cuts the sentence into items at every
   code chip and gaps them apart. The button rides at the end of the line. */
.say {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.say > .pn-btn {
  margin-left: var(--pn-space-2);
  vertical-align: middle;
}

.say > .cmd {
  width: fit-content;
  margin-top: var(--pn-space-2);
}

@container shell-main (max-width: 640px) {
  .fact {
    grid-template-columns: minmax(0, 1fr);
  }

  dt {
    grid-row: auto;
  }
}
</style>
