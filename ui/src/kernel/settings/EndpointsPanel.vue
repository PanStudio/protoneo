<script setup lang="ts">
// Model servers on this machine or the LAN. Discovery probes them and fills
// the model catalog; runs use the lineup's gateway routes, so a server here
// becomes usable in a run once a lineup names it.
import { computed, ref } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore, type EndpointSetting } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import { useToastsStore } from '../stores/toasts'
import PBadge from '../ui/PBadge.vue'
import PButton from '../ui/PButton.vue'

const settings = useSettingsStore()
const system = useSystemStore()
const toasts = useToastsStore()
const lists = computed(() => settings.endpoints())
const adding = ref(false)
const draft = ref({ display_name: '', url: '', type: 'openai', location: 'lan' })
const error = ref<string | null>(null)

async function write(localhost: EndpointSetting[], lan: EndpointSetting[]): Promise<void> {
  error.value = null
  try {
    await settings.save({ localhost_endpoints: localhost, lan_endpoints: lan })
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
}

function toggle(e: EndpointSetting): void {
  const flip = (list: EndpointSetting[]) => list.map((x) => (x.id === e.id ? { ...x, enabled: !x.enabled } : x))
  void write(flip(lists.value.localhost), flip(lists.value.lan))
}

function remove(e: EndpointSetting): void {
  const drop = (list: EndpointSetting[]) => list.filter((x) => x.id !== e.id)
  void write(drop(lists.value.localhost), drop(lists.value.lan))
}

async function add(): Promise<void> {
  const d = draft.value
  const id = `${d.location}-${d.display_name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
  const entry: EndpointSetting = { id, display_name: d.display_name.trim(), url: d.url.trim(), type: d.type, enabled: true, location: d.location }
  const { localhost, lan } = lists.value
  await write(d.location === 'localhost' ? [...localhost, entry] : localhost, d.location === 'lan' ? [...lan, entry] : lan)
  if (!error.value) {
    adding.value = false
    draft.value = { display_name: '', url: '', type: 'openai', location: 'lan' }
  }
}

async function discover(): Promise<void> {
  try {
    await system.discover()
    toasts.push(`Discovery found ${system.catalog.length} models`, 'ok')
  } catch (cause) {
    toasts.push(cause instanceof ApiError ? cause.message : String(cause), 'bad')
  }
}
</script>

<template>
  <div class="eps">
    <div class="pn-scroll-x">
      <table class="pn-table">
        <thead><tr><th>Server</th><th>Address</th><th>Protocol</th><th>Where</th><th>Probed</th><th /></tr></thead>
        <tbody>
          <tr v-for="e in [...lists.localhost, ...lists.lan]" :key="e.id">
            <td><b>{{ e.display_name }}</b></td>
            <td class="pn-mono">{{ e.url }}</td>
            <td>{{ e.type === 'ollama' ? 'Ollama' : 'OpenAI-compatible' }}</td>
            <td><PBadge>{{ e.location === 'localhost' ? 'This machine' : 'LAN' }}</PBadge></td>
            <td><label class="pn-check"><input type="checkbox" :checked="e.enabled" @change="toggle(e)" />{{ e.enabled ? 'Yes' : 'No' }}</label></td>
            <td class="r"><PButton size="sm" variant="ghost" icon="close" :label="`Remove ${e.display_name}`" @click="remove(e)" /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <form v-if="adding" class="add" @submit.prevent="add">
      <label class="f"><span>Name</span><input v-model="draft.display_name" class="pn-input" required placeholder="Research server" /></label>
      <label class="f wide"><span>Address</span><input v-model="draft.url" class="pn-input pn-mono" required type="url" placeholder="http://server:1234/v1" /></label>
      <label class="f"><span>Protocol</span>
        <select v-model="draft.type" class="pn-input"><option value="openai">OpenAI-compatible</option><option value="ollama">Ollama</option></select>
      </label>
      <label class="f"><span>Where</span>
        <select v-model="draft.location" class="pn-input"><option value="lan">LAN</option><option value="localhost">This machine</option></select>
      </label>
      <div class="acts">
        <PButton @click="adding = false">Cancel</PButton>
        <PButton type="submit" variant="primary" :loading="settings.saving">Add server</PButton>
      </div>
    </form>
    <div v-else class="acts">
      <PButton icon="plus" @click="adding = true">Connect a model server</PButton>
      <PButton icon="refresh" :loading="system.discovering" @click="discover">Discover models</PButton>
      <span class="pn-faint">{{ system.catalog.length }} models in the catalog</span>
    </div>
    <p v-if="error" class="err" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.eps {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.r {
  text-align: right;
}

.add {
  display: grid;
  grid-template-columns: 1fr 2fr 1fr 1fr;
  gap: 10px;
  padding: 12px;
  background: var(--pn-surface-muted);
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.acts {
  grid-column: 1 / -1;
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

@media (max-width: 700px) {
  .add {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
