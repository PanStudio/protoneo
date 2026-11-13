<script setup lang="ts">
// One cloud sign-in as a ruled row: who it is signed in as, which seats use
// it, and the sign-in itself through the provider's OAuth page. In callback
// mode the server receives the redirect itself; the paste field stays
// available because a browser on another machine cannot reach the server's
// callback port.
import { computed, onBeforeUnmount, ref } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore, type LoginStart } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import { useToastsStore } from '../stores/toasts'
import PButton from '../ui/PButton.vue'
import PDialog from '../ui/PDialog.vue'
import { formatWhen } from '../ui/status'
import { roleLabel, subscriptionFor, type Subscription } from './adapters'

const props = defineProps<{ sub: Subscription }>()
const settings = useSettingsStore()
const system = useSystemStore()
const toasts = useToastsStore()
const flow = ref<LoginStart | null>(null)
const pasted = ref('')
const busy = ref(false)
const confirming = ref(false)
const error = ref<string | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null

// The seats of the lineup in use that route through this sign-in.
const seats = computed(() =>
  (system.lineup?.roles ?? []).filter((r) => subscriptionFor(r.route, system.subscriptions)?.provider === props.sub.provider),
)
const seatLine = computed(() => {
  const n = seats.value.length
  if (!n) return 'No seat of the lineup uses it'
  const names = seats.value.slice(0, 3).map((r) => roleLabel(r.role)).join(', ')
  return `${n} ${n === 1 ? 'seat uses' : 'seats use'} it: ${names}${n > 3 ? ` and ${n - 3} more` : ''}`
})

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

function cancel(): void {
  stop()
  flow.value = null
  pasted.value = ''
}

async function signOut(): Promise<void> {
  busy.value = true
  error.value = null
  try {
    await settings.logout(props.sub.provider)
    confirming.value = false
    await system.load()
    toasts.push(`Signed out of ${props.sub.name}`)
  } catch (cause) {
    confirming.value = false
    error.value = problem(cause)
  } finally {
    busy.value = false
  }
}

onBeforeUnmount(stop)
</script>

<template>
  <li :class="['sub', { in: sub.loggedIn, waits: !sub.loggedIn && seats.length }]">
    <div class="line">
      <span class="lamp" aria-hidden="true" />
      <div class="who">
        <b>{{ sub.name }}</b>
        <span class="state">
          <template v-if="sub.loggedIn">Signed in<template v-if="sub.account"> as {{ sub.account }}</template><template v-if="sub.plan"> · {{ sub.plan }} plan</template></template>
          <template v-else-if="seats.length">Not signed in, and the lineup needs it</template>
          <template v-else>Not signed in</template>
        </span>
      </div>
      <span class="acts">
        <template v-if="sub.loginCommand" />
        <PButton v-else-if="sub.loggedIn" size="sm" :loading="busy" @click="seats.length ? (confirming = true) : signOut()">Sign out</PButton>
        <PButton v-else-if="!flow" size="sm" icon="link" :loading="busy" @click="start">Sign in</PButton>
        <PButton v-else size="sm" @click="cancel">Cancel</PButton>
      </span>
    </div>
    <p class="seats">{{ seatLine }}.</p>
    <p class="how">
      <template v-if="sub.loginCommand && sub.loggedIn">Uses this machine’s own sign-in. </template>
      <template v-else-if="sub.loginCommand">Run <span class="pn-mono cmd">{{ sub.loginCommand }}</span> in a terminal on this machine, then check the sign-ins again. </template>
      <template v-else-if="sub.loggedIn && sub.expiresAt">The token renews before {{ formatWhen(sub.expiresAt) }}. </template>
      Lineups reach it through <span class="pn-mono">{{ sub.routePrefix ?? 'codex/' }}&lt;model&gt;</span> routes.
    </p>
    <div v-if="flow" class="flow pn-yours">
      <p>
        A sign-in page opened in a new tab.
        <template v-if="flow.mode === 'callback'">This row updates when you finish there.</template>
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
    <PDialog v-model:open="confirming" :title="`Sign out of ${sub.name}?`" primary="Sign out" danger :busy="busy" @confirm="signOut">
      <p>{{ seatLine }}. Until you sign in again, {{ seats.length === 1 ? 'that seat waits' : 'those seats wait' }} on you and a run that needs {{ seats.length === 1 ? 'it' : 'them' }} stops.</p>
    </PDialog>
  </li>
</template>

<style scoped>
.sub {
  flex-direction: column;
  align-items: stretch;
  gap: var(--pn-space-1);
  padding: var(--pn-space-4) 0;
}

.line {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  min-width: 0;
}

.lamp {
  flex: none;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  border: 1.5px solid var(--pn-border-strong);
}

.in .lamp {
  border-color: var(--pn-ok);
  background: var(--pn-ok);
}

.waits .lamp {
  border-color: var(--pn-warn);
}

.who {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
  min-width: 0;
}

.who b {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.state {
  color: var(--pn-text-muted);
}

.waits .state {
  color: var(--pn-warn);
}

.acts {
  flex: none;
  display: flex;
  gap: var(--pn-space-2);
}

.seats,
.how,
.flow,
.err {
  margin-left: calc(9px + var(--pn-space-3));
}

.seats {
  color: var(--pn-text);
}

.how {
  color: var(--pn-text-faint);
}

.cmd {
  color: var(--pn-text);
}

.flow {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4);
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

.row .pn-input {
  flex: 1;
  min-width: 0;
}

.err {
  color: var(--pn-danger);
}
</style>
