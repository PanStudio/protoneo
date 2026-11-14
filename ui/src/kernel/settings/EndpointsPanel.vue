<script setup lang="ts">
// Model servers on this machine or the local network. Discovery asks each one
// for its models and fills the catalog; runs use the lineup's gateway routes,
// so a server here serves a run once a lineup names it. Each server says
// honestly how it stood at the last check, with the raw detail folded.
import { computed, ref } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore, type EndpointSetting } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import { useToastsStore } from '../stores/toasts'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PField from '../ui/PField.vue'
import PIcon from '../ui/PIcon.vue'
import PStatus from '../ui/PStatus.vue'
import { formatWhen } from '../ui/status'
import { lineupNodes, whereOfEndpoint, WHERE_LABEL } from './adapters'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'

const settings = useSettingsStore()
const system = useSystemStore()
const toasts = useToastsStore()
const lists = computed(() => settings.endpoints())
const all = computed(() => [...lists.value.localhost, ...lists.value.lan])
// The lineup's own nodes off this machine: reached through the model gateway, not listed here.
const gatewayNodes = computed(() => lineupNodes(system.lineup).filter((n) => n.where === 'network').map((n) => n.node))
const listWords = (xs: readonly string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}` : (xs[0] ?? ''))
const draft = ref({ display_name: '', url: '', type: 'openai', location: 'lan' })
const error = ref<string | null>(null)

// The models each server listed at its last answer, kept by the server per endpoint id.
const known = computed<Record<string, unknown>>(() => {
  const d = settings.raw.discovered_models
  return typeof d === 'object' && d !== null && !Array.isArray(d) ? (d as Record<string, unknown>) : {}
})

function modelsOf(e: EndpointSetting): string[] {
  const m = known.value[e.id]
  return Array.isArray(m) ? m.map((x) => (typeof x === 'object' && x && 'id' in x ? String((x as { id: unknown }).id) : String(x))) : []
}

const plural = (n: number) => `${n} ${n === 1 ? 'model' : 'models'}`
/** When a check ran, said inside a sentence: "today at 14:04", "yesterday", "on 3 Nov". */
function at(iso: string): string {
  const w = formatWhen(iso)
  if (w.startsWith('Today ')) return `today at ${w.slice(6)}`
  return w === 'Yesterday' ? 'yesterday' : `on ${w}`
}

function standing(e: EndpointSetting): { status: string; label: string; say: string } {
  if (!e.enabled) return { status: 'skipped', label: 'Switched off', say: 'Discovery skips it until you switch it on.' }
  if (system.discovering) return { status: 'running', label: 'Checking…', say: 'Asking it for its models now.' }
  const live = system.liveCheck(e.id)
  if (live) {
    const when = at(live.at)
    if (live.online && live.models)
      return { status: 'ready', label: `Answered: ${plural(live.models)}`, say: `It listed ${plural(live.models)} when checked ${when}${live.loaded ? `, with ${live.loaded} loaded` : ''}.` }
    if (live.online)
      return { status: 'paused', label: 'Answers, no model loaded', say: `It answered ${when} but has no model loaded. Load one in the server, then check again.` }
    return { status: 'failed', label: 'Did not answer', say: `Nothing answered at ${e.url} ${when}. Is the server running, and is the address right?` }
  }
  // Never checked from this browser: what the server listed when discovery last asked.
  const n = modelsOf(e).length
  if (n) return { status: 'ready', label: `Listed ${n} ${n === 1 ? 'model' : 'models'}`, say: 'It listed its models when discovery last asked. Check the servers to ask again.' }
  return {
    status: 'paused',
    label: 'No models listed',
    say: 'It listed no models when discovery last asked, or it has not been asked yet. The server may be off, or the address may be wrong.',
  }
}

/** Saves both lists; a failure is said inline by the form, or as a toast for a row's switch. */
async function write(localhost: EndpointSetting[], lan: EndpointSetting[], inline = false): Promise<boolean> {
  error.value = null
  try {
    await settings.save({ localhost_endpoints: localhost, lan_endpoints: lan })
    return true
  } catch (cause) {
    const say = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
    if (inline) error.value = say
    else toasts.push(`Not saved: ${say}`, 'bad')
    return false
  }
}

async function toggle(e: EndpointSetting): Promise<void> {
  const flip = (list: EndpointSetting[]) => list.map((x) => (x.id === e.id ? { ...x, enabled: !x.enabled } : x))
  if ((await write(flip(lists.value.localhost), flip(lists.value.lan))) && !e.enabled) await discover(e)
}

async function add(): Promise<void> {
  const d = draft.value
  const id = `${d.location}-${d.display_name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
  const entry: EndpointSetting = { id, display_name: d.display_name.trim(), url: d.url.trim(), type: d.type, enabled: true, location: d.location }
  const { localhost, lan } = lists.value
  if (!(await write(d.location === 'localhost' ? [...localhost, entry] : localhost, d.location === 'lan' ? [...lan, entry] : lan, true))) return
  draft.value = { display_name: '', url: '', type: 'openai', location: 'lan' }
  await discover(entry)
}

/** Asks every switched-on server for its models; with `one`, says how that server answered. */
async function discover(one?: EndpointSetting): Promise<void> {
  try {
    await system.discover()
    await settings.load()
  } catch (cause) {
    toasts.push(`Could not check the servers: ${cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)}`, 'bad')
    return
  }
  if (one) {
    const live = system.liveCheck(one.id)
    if (live?.online) toasts.push(`${one.display_name} answered: ${live.models ? plural(live.models) : 'no model loaded'}`, live.models ? 'ok' : 'info', { actor: 'machine' })
    else toasts.push(`${one.display_name} did not answer at ${one.url}`, 'bad', { actor: 'machine' })
    return
  }
  if (!all.value.some((e) => e.enabled)) {
    toasts.push('No server is switched on, so none was asked. Switch one on below.', 'info', { actor: 'machine' })
    return
  }
  const silent = all.value.filter((e) => e.enabled && system.liveCheck(e.id)?.online === false).map((e) => e.display_name)
  toasts.push(
    silent.length ? `Checked the servers: ${listWords(silent)} did not answer` : `Checked the servers: ${plural(system.catalog.length)} found`,
    silent.length ? 'bad' : 'ok',
    { actor: 'machine' },
  )
}
</script>

<template>
  <section class="set-panel" aria-labelledby="set-endpoints-h">
    <SettingsHead section="endpoints">
      <template #meta>
        <span class="pn-num">{{ system.catalog.length ? `${plural(system.catalog.length)} found on these servers` : 'No models found on these servers yet' }}</span>
        <span v-if="gatewayNodes.length">
          {{ listWords(gatewayNodes) }} {{ gatewayNodes.length === 1 ? 'is' : 'are' }} reached through the model gateway, so {{ gatewayNodes.length === 1 ? 'it is' : 'they are' }} under
          <RouterLink to="/settings/models">Models</RouterLink>
        </span>
      </template>
      <template #actions>
        <PButton size="sm" icon="refresh" :loading="system.discovering" @click="discover()">Check the servers</PButton>
      </template>
    </SettingsHead>

    <SettingsGroup title="Servers" :count="all.length" lede="Switching a server on asks it for its models at once. Switch it off to keep discovery from asking it.">
      <PEmpty v-if="!all.length" title="No model servers yet" icon="server">
        If you run LM Studio, Ollama or another OpenAI-compatible server, connect it below and its models join the catalog.
      </PEmpty>
      <ul v-else class="pn-rows">
        <li v-for="e in all" :key="e.id" :class="['server', { off: !e.enabled }]">
          <div class="line">
            <span class="where"><PIcon name="server" :size="14" />{{ WHERE_LABEL[whereOfEndpoint(e.location)] }}</span>
            <b class="name">{{ e.display_name }}</b>
            <PStatus class="state" :status="standing(e).status" :label="standing(e).label" />
            <label class="sw">
              <input class="pn-switch" type="checkbox" :checked="e.enabled" :disabled="settings.saving" @change="void toggle(e)" />
              <span class="pn-sr-only">Ask {{ e.display_name }} for models</span>
            </label>
          </div>
          <p class="say">{{ standing(e).say }}</p>
          <details class="raw">
            <summary>Details</summary>
            <dl>
              <dt>Address</dt><dd class="pn-mono">{{ e.url }}</dd>
              <dt>Protocol</dt><dd>{{ e.type === 'ollama' ? 'Ollama' : 'OpenAI-compatible' }}</dd>
              <dt>Id</dt><dd class="pn-mono">{{ e.id }}</dd>
              <dt>Models</dt><dd class="pn-mono">{{ modelsOf(e).join(', ') || 'none listed' }}</dd>
              <template v-if="system.liveCheck(e.id)"><dt>Checked</dt><dd>{{ formatWhen(system.liveCheck(e.id)!.at) }}</dd></template>
            </dl>
          </details>
        </li>
      </ul>
    </SettingsGroup>

    <SettingsGroup title="Connect a server" lede="The address is where the server answers, usually ending in /v1. Adding it asks it for its models once. A server stays listed after that; switch it off to stop asking it.">
      <form class="add pn-yours" @submit.prevent="add">
        <PField v-slot="{ id }" label="Name" hint="What you call it, e.g. Desk GPU.">
          <input :id="id" v-model="draft.display_name" class="pn-input" required placeholder="Desk GPU" />
        </PField>
        <PField v-slot="{ id }" label="Address" hint="Its base address, with the port.">
          <input :id="id" v-model="draft.url" class="pn-input pn-mono" required type="url" placeholder="http://192.168.1.20:1234/v1" />
        </PField>
        <fieldset class="pick">
          <legend class="pn-label">Protocol</legend>
          <div class="pn-seg">
            <label :class="{ on: draft.type === 'openai' }"><input v-model="draft.type" type="radio" value="openai" />OpenAI-compatible</label>
            <label :class="{ on: draft.type === 'ollama' }"><input v-model="draft.type" type="radio" value="ollama" />Ollama</label>
          </div>
        </fieldset>
        <fieldset class="pick">
          <legend class="pn-label">Where it runs</legend>
          <div class="pn-seg">
            <label :class="{ on: draft.location === 'localhost' }"><input v-model="draft.location" type="radio" value="localhost" />This machine</label>
            <label :class="{ on: draft.location === 'lan' }"><input v-model="draft.location" type="radio" value="lan" />Local network</label>
          </div>
        </fieldset>
        <div class="acts">
          <p v-if="error" class="err" role="alert">Not saved: {{ error }}</p>
          <PButton type="submit" variant="primary" icon="plus" :loading="settings.saving">Add server</PButton>
        </div>
      </form>
    </SettingsGroup>
  </section>
</template>

<style scoped>
.server {
  flex-direction: column;
  align-items: stretch;
  gap: 2px;
  padding: var(--pn-space-4) 0;
}

.line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
}

.where {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: 128px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 550;
}

.name {
  flex: 1 1 140px;
  font-weight: 600;
}

.off .name {
  color: var(--pn-text-muted);
}

.state {
  flex: 0 1 auto;
  min-width: 0;
}

.sw {
  display: inline-flex;
}

.say,
.raw {
  margin-left: calc(128px + var(--pn-space-4));
}

.say {
  color: var(--pn-text-muted);
}

.raw {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.raw summary {
  width: fit-content;
  cursor: pointer;
}

.raw dl {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 2px var(--pn-space-3);
  margin: var(--pn-space-2) 0 0;
}

.raw dd {
  margin: 0;
  color: var(--pn-text-muted);
  overflow-wrap: anywhere;
}

.add {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--pn-space-4) var(--pn-space-5);
  padding: var(--pn-space-5);
}

.pick {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.pick legend {
  margin-bottom: 5px;
  padding: 0;
}

.pn-seg > label {
  position: relative;
  white-space: nowrap;
}

.acts {
  grid-column: 1 / -1;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-3);
}

.err {
  flex: 1;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

@container shell-main (max-width: 640px) {
  .where {
    width: auto;
  }

  .say,
  .raw {
    margin-left: 0;
  }

  .add {
    grid-template-columns: minmax(0, 1fr);
    padding: var(--pn-space-4);
  }
}
</style>
