<script setup lang="ts">
// How to put a lineup in use, for someone who has never done it. The server
// reads a lineup file when it starts, so the steps happen in a terminal: when
// the data folder already holds lineup files, name them with the exact command
// for each; else walk from nothing to a file, with an example to copy.
import { computed } from 'vue'
import type { LineupSummary } from '../stores/settings'
import CopyCommand from './CopyCommand.vue'
import PButton from '../ui/PButton.vue'

const props = defineProps<{ lineups: readonly LineupSummary[]; switching?: string | null }>()
const emit = defineEmits<{ use: [name: string] }>()

const ready = computed(() => props.lineups.filter((l) => l.valid && !l.active))
const broken = computed(() => props.lineups.filter((l) => !l.valid))

const CLOUD = /^(codex|claude)\//
function places(l: LineupSummary): string {
  const cloud = l.roles.filter((r) => CLOUD.test(r.route)).length
  const home = l.roles.length - cloud
  if (!cloud) return 'all on your own machines'
  if (!home) return 'all in the cloud'
  return `${home} on your own machines, ${cloud} in the cloud`
}

const EXAMPLE = `name: my-lineup
gateway:            # the variables that hold the gateway's address and key
  base_url_env: LLM_BASE_URL
  api_key_env: LLM_API_KEY
nodes:
  laptop: { resident_models: 1 }
models:
  local:
    route: qwen3-8b   # the model's name at your gateway
    node: laptop
    family: qwen
    context_window: 32768
    capabilities: { tools: true, json_schema: true }
roles:
  panel: { technical: local, clarity: local, skeptic: local }
  synthesizer: local
  report_writer: local
  reader: local
`
</script>

<template>
  <div class="howto">
    <template v-if="ready.length">
      <p class="lede">
        {{ ready.length === 1 ? 'A lineup file is' : `${ready.length} lineup files are` }} in your data folder. Use the one you want; new reviews start on it at once.
      </p>
      <ul class="files">
        <li v-for="l in ready" :key="l.name" class="file">
          <p class="f-head">
            <b class="pn-mono">{{ l.name }}</b>
            <span class="pn-muted">{{ l.roles.length }} {{ l.roles.length === 1 ? 'seat' : 'seats' }}, {{ places(l) }}</span>
          </p>
          <PButton size="sm" :loading="switching === l.name" :disabled="!!switching" @click="emit('use', l.name)">Use {{ l.name }}</PButton>
        </li>
      </ul>
    </template>

    <ol v-else class="steps">
      <li>
        <b>Find your data folder.</b> In a terminal, this prints where it is:
        <CopyCommand command="protoneo data" />
      </li>
      <li>
        <b>Save a lineup file in its <code>lineups</code> folder,</b> for example <code>lineups/my-lineup.yaml</code>. It names your model
        gateway and the model in each seat.
        <details class="example">
          <summary>What goes in a lineup file</summary>
          <pre class="pn-mono">{{ EXAMPLE }}</pre>
          <p class="pn-faint">
            Seats on a gateway keep your documents on your own machines. A route that starts with <code>claude/</code>
            or <code>codex/</code> runs on that cloud subscription instead, and what the seat reads goes to its provider.
          </p>
        </details>
      </li>
      <li><b>Come back and check again.</b> The file shows up here; use it, and its seats show up. After that you can change any seat here.</li>
    </ol>

    <ul v-if="broken.length" class="broken" aria-label="Lineup files that cannot be used">
      <li v-for="l in broken" :key="l.name">
        <b class="pn-mono">{{ l.name }}</b> cannot be used: {{ l.error ?? 'the file does not parse' }}
      </li>
    </ul>
  </div>
</template>

<style scoped>
.howto {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  max-width: 62ch;
  text-align: left;
}

.lede {
  margin: 0;
}

.files,
.broken {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.file {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.f-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
  margin: 0;
}

.f-head b {
  color: var(--pn-text);
}

.steps {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  margin: 0;
  padding: 0;
  list-style: none;
  counter-reset: how;
}

.steps > li {
  position: relative;
  padding-left: 30px;
  counter-increment: how;
}

.steps .cmd,
.example {
  margin-top: 6px;
}

.steps > li::before {
  content: counter(how);
  position: absolute;
  top: 0;
  left: 0;
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border: 1px solid var(--pn-border-strong);
  border-radius: 50%;
  font-size: var(--pn-text-xs);
  font-variant-numeric: tabular-nums;
  color: var(--pn-text-muted);
}

.steps b {
  color: var(--pn-text);
  font-weight: 600;
}

.steps code {
  white-space: nowrap;
}

.example summary {
  width: fit-content;
  color: var(--pn-accent);
  font-size: var(--pn-text-sm);
  cursor: pointer;
}

.example pre {
  margin: var(--pn-space-2) 0;
  padding: var(--pn-space-3);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.55;
  overflow-x: auto;
}

.example p {
  margin: 0;
  font-size: var(--pn-text-sm);
}

.broken li {
  font-size: var(--pn-text-sm);
  color: var(--pn-danger);
}
</style>
