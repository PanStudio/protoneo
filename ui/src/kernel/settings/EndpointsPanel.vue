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
import PEmpty from '../ui/PEmpty.vue'
import PIcon from '../ui/PIcon.vue'

const settings = useSettingsStore()
const system = useSystemStore()
const toasts = useToastsStore()
const lists = computed(() => settings.endpoints())
const all = computed(() => [...lists.value.localhost, ...lists.value.lan])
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
  <section class="eps" aria-labelledby="eps-h">
    <div class="pn-section-head">
      <div>
        <h2 id="eps-h">Endpoints</h2>
        <p>Local and LAN model servers probed during model discovery.</p>
      </div>
      <span class="pn-faint pn-num count">{{ system.catalog.length }} models in catalog</span>
      <PButton size="sm" icon="refresh" :loading="system.discovering" @click="discover">Discover models</PButton>
    </div>

    <PEmpty v-if="!all.length" title="No model servers configured" icon="server">
      Add an OpenAI-compatible or Ollama server on this machine or the local network to discover its models.
    </PEmpty>
    <ul v-else class="servers">
      <li v-for="e in all" :key="e.id" :class="['server', 'pn-card', { off: !e.enabled }]">
        <span class="tile" aria-hidden="true"><PIcon name="server" :size="18" /></span>
        <div class="who">
          <b>{{ e.display_name }}</b>
          <span class="pn-mono addr">{{ e.url }}</span>
        </div>
        <span class="meta">
          <span class="kind">{{ e.type === 'ollama' ? 'Ollama' : 'OpenAI-compatible' }}</span>
          <PBadge>{{ e.location === 'localhost' ? 'This machine' : 'LAN' }}</PBadge>
          <label class="probe">
            <input class="pn-switch" type="checkbox" :checked="e.enabled" @change="toggle(e)" />
            <span>{{ e.enabled ? 'Enabled' : 'Paused' }}</span>
          </label>
        </span>
        <PButton class="rm" size="sm" variant="ghost" icon="close" :label="`Remove ${e.display_name}`" @click="remove(e)" />
      </li>
    </ul>

    <form v-if="adding" class="add pn-card" @submit.prevent="add">
      <label class="f"><span>Name</span><input v-model="draft.display_name" class="pn-input" required placeholder="Research server" /></label>
      <label class="f wide"><span>Address</span><input v-model="draft.url" class="pn-input pn-mono" required type="url" placeholder="http://server:1234/v1" /></label>
      <label class="f"><span>Protocol</span>
        <select v-model="draft.type" class="pn-input"><option value="openai">OpenAI-compatible</option><option value="ollama">Ollama</option></select>
      </label>
      <label class="f"><span>Location</span>
        <select v-model="draft.location" class="pn-input"><option value="lan">LAN</option><option value="localhost">This machine</option></select>
      </label>
      <div class="acts">
        <PButton @click="adding = false">Cancel</PButton>
        <PButton type="submit" variant="primary" :loading="settings.saving">Add server</PButton>
      </div>
    </form>
    <div v-else class="acts">
      <PButton variant="primary" icon="plus" @click="adding = true">Connect a server</PButton>
    </div>
    <p v-if="error" class="err" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.eps {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.count {
  font-size: var(--pn-text-xs);
}

.servers {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.server {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3) var(--pn-space-4);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-3) var(--pn-space-4);
  font-size: var(--pn-text-sm);
}

.tile {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface-muted);
  color: var(--pn-text-muted);
}

.server.off .tile,
.server.off .who b {
  color: var(--pn-text-faint);
}

.who {
  flex: 1 1 260px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.who b {
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.addr {
  color: var(--pn-text-muted);
  overflow-wrap: anywhere;
}

.kind {
  color: var(--pn-text-muted);
}

.probe {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-width: 104px;
  font-weight: 500;
  cursor: pointer;
}

.add {
  display: grid;
  grid-template-columns: 1fr 2fr 1fr 1fr;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4);
}

.f {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.acts {
  grid-column: 1 / -1;
  display: flex;
  gap: var(--pn-space-2);
  align-items: center;
  flex-wrap: wrap;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

/* Wide, the facts sit in the row; on a phone they drop under the name and the remove button stays top right. */
.meta {
  display: contents;
}

@media (max-width: 700px) {
  .add {
    grid-template-columns: minmax(0, 1fr);
  }

  .server {
    display: grid;
    grid-template-columns: 36px minmax(0, 1fr) auto;
    align-items: start;
    gap: var(--pn-space-2) var(--pn-space-3);
  }

  .rm {
    grid-area: 1 / 3;
  }

  .meta {
    grid-area: 2 / 2 / auto / -1;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--pn-space-2) var(--pn-space-3);
  }
}
</style>
