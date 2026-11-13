<script setup lang="ts">
// Sign in with a subscription through the provider's OAuth page. In callback
// mode the server receives the redirect itself; the paste field stays
// available because a browser on another machine cannot reach the server's
// callback port.
import { onBeforeUnmount, ref } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore, type LoginStart } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import { useToastsStore } from '../stores/toasts'
import PBadge from '../ui/PBadge.vue'
import PButton from '../ui/PButton.vue'
import { formatWhen } from '../ui/status'
import type { Subscription } from './adapters'

const props = defineProps<{ sub: Subscription }>()
const settings = useSettingsStore()
const system = useSystemStore()
const toasts = useToastsStore()
const flow = ref<LoginStart | null>(null)
const pasted = ref('')
const busy = ref(false)
const error = ref<string | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null

function stop(): void {
  if (timer) clearTimeout(timer)
  timer = null
}

function problem(cause: unknown): string {
  return cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
}

async function finish(ok: boolean, message?: string | null): Promise<void> {
  stop()
  flow.value = null
  pasted.value = ''
  if (ok) {
    toasts.push(`Signed in to ${props.sub.name}`, 'ok')
    await system.load()
  } else error.value = message ?? 'Sign-in failed.'
}

async function poll(): Promise<void> {
  if (!flow.value) return
  try {
    const s = await settings.loginStatus(props.sub.provider, flow.value.flow_id)
    if (s.state === 'complete') return finish(true)
    if (s.state === 'failed') return finish(false, s.error)
  } catch (cause) {
    return finish(false, problem(cause))
  }
  timer = setTimeout(() => void poll(), 2000)
}

async function start(): Promise<void> {
  error.value = null
  busy.value = true
  try {
    flow.value = await settings.startLogin(props.sub.provider)
    window.open(flow.value.authorize_url, '_blank', 'noopener')
    if (flow.value.mode === 'callback') timer = setTimeout(() => void poll(), 2000)
  } catch (cause) {
    error.value = problem(cause)
  } finally {
    busy.value = false
  }
}

async function submitPaste(): Promise<void> {
  if (!flow.value || !pasted.value.trim()) return
  busy.value = true
  try {
    const s = await settings.completeLogin(props.sub.provider, flow.value.flow_id, pasted.value.trim())
    await finish(s.state === 'complete', s.error)
  } catch (cause) {
    error.value = problem(cause)
  } finally {
    busy.value = false
  }
}

async function signOut(): Promise<void> {
  busy.value = true
  try {
    await settings.logout(props.sub.provider)
    await system.load()
    toasts.push(`Signed out of ${props.sub.name}`)
  } catch (cause) {
    error.value = problem(cause)
  } finally {
    busy.value = false
  }
}

onBeforeUnmount(stop)
</script>

<template>
  <article :class="['sub', 'pn-card', { in: sub.loggedIn }]">
    <div class="head">
      <span class="lamp" aria-hidden="true" />
      <b>{{ sub.name }}</b>
      <span class="state">{{ sub.loggedIn ? 'Signed in' : 'Signed out' }}</span>
      <PBadge tone="warn">Cloud</PBadge>
      <span class="grow" />
      <template v-if="sub.loginCommand" />
      <PButton v-else-if="sub.loggedIn" size="sm" :loading="busy" @click="signOut">Sign out</PButton>
      <PButton v-else-if="!flow" size="sm" icon="link" :loading="busy" @click="start">Sign in to {{ sub.name }}</PButton>
      <PButton v-else size="sm" @click="finish(false, 'Sign-in cancelled.')">Cancel</PButton>
    </div>
    <p v-if="sub.loginCommand" class="pn-muted">
      <template v-if="sub.loggedIn">{{ sub.account ?? 'Account hidden' }}<template v-if="sub.plan"> · {{ sub.plan }}</template> · uses this machine's login. </template>
      <template v-else>Run <span class="pn-mono">{{ sub.loginCommand }}</span> in a terminal on this machine, then reload. </template>
      Lineups can bind roles to <span class="pn-mono">{{ sub.routePrefix }}&lt;model&gt;</span> routes.
    </p>
    <p v-else-if="sub.loggedIn" class="pn-muted">
      {{ sub.account ?? 'Account hidden' }}<template v-if="sub.plan"> · {{ sub.plan }}</template><template v-if="sub.expiresAt"> · token refreshes before {{ formatWhen(sub.expiresAt) }}</template>
    </p>
    <p v-else class="pn-muted">
      Lineups can bind roles to <span class="pn-mono">codex/&lt;model&gt;</span> routes once you sign in.
    </p>
    <div v-if="flow" class="flow">
      <p>
        A sign-in page opened in a new tab.
        <template v-if="flow.mode === 'callback'">This page updates when you finish there.</template>
        <a :href="flow.authorize_url" target="_blank" rel="noopener">Open it again</a>
      </p>
      <label class="paste">
        <span>{{ flow.mode === 'callback' ? 'If the browser is on another machine, paste' : 'Paste' }} the address you land on after signing in:</span>
        <span class="row">
          <input v-model="pasted" class="pn-input pn-mono" placeholder="http://localhost:1455/auth/callback?code=…" @keydown.enter="submitPaste" />
          <PButton size="sm" variant="primary" :disabled="!pasted.trim()" :loading="busy" @click="submitPaste">Complete sign-in</PButton>
        </span>
      </label>
    </div>
    <p v-if="error" class="err" role="alert">{{ error }}</p>
  </article>
</template>

<style scoped>
.sub {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: var(--pn-space-4);
  font-size: var(--pn-text-sm);
}

.head {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  flex-wrap: wrap;
  min-height: var(--pn-control-height-sm);
}

.lamp {
  flex: none;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--pn-border-strong);
}

.in .lamp {
  background: var(--pn-ok);
  box-shadow: 0 0 0 4px var(--pn-ok-soft);
}

.head b {
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.state {
  color: var(--pn-text-muted);
}

.sub > p {
  padding-left: calc(9px + var(--pn-space-3));
  line-height: 1.5;
}

.grow {
  flex: 1;
}

.flow {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4);
  border-radius: var(--pn-radius);
  background: var(--pn-surface-muted);
}

.paste {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.row {
  display: flex;
  gap: 6px;
}

.err {
  color: var(--pn-danger);
}
</style>
