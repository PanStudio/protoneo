<script setup lang="ts">
// The drive bar (spec 09, shell): on every page, what waits on you and what the
// machines are doing, so you never go looking. Your count is the one filled ink
// object in the chrome; the machines' count is pencil. The list is the waiting
// store's, the same one Home leads with.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { signInsWanted } from '../settings/adapters'
import { useAppsStore } from '../stores/apps'
import { useConnectionStore } from '../stores/connection'
import { useRunsStore } from '../stores/runs'
import { useSystemStore } from '../stores/system'
import { useThemeStore } from '../stores/theme'
import { placeOf, useWaitingStore } from '../stores/waiting'
import PIcon from '../ui/PIcon.vue'
import PPopover from '../ui/PPopover.vue'
import PWorking from '../ui/PWorking.vue'
import ProtoNeoMark from './ProtoNeoMark.vue'

defineEmits<{ openPalette: []; openShortcuts: []; openNav: [] }>()
const apps = useAppsStore()
const runs = useRunsStore()
const waiting = useWaitingStore()
const theme = useThemeStore()
const route = useRoute()

const youOpen = ref(false)
const machOpen = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null
const load = (force = false) => void waiting.load(force)

const count = computed(() => waiting.count)
// The count ticks like a counter wheel when it changes: up from below, down from above.
const tick = ref<'' | 'up' | 'down'>('')
watch(count, (n, o) => (tick.value = n > o ? 'up' : 'down'))
const known = computed(() => waiting.status === 'ready')
// Out of touch, or a list missed: the chips keep what they last read and never
// claim "nothing".
const connection = useConnectionStore()
const unread = computed(() => connection.lost || waiting.unread)
const system = useSystemStore()
// With nothing waiting from the machines, a server with no seated models, or
// seats on a sign-in nobody holds, still waits on you: nothing runs whole until
// setup is done. Read from the summary the side nav already loads.
const signIn = computed(() => signInsWanted(system.lineup?.roles.map((r) => r.route) ?? [], system.subscriptions)[0] ?? null)
const setupWaits = computed(() => {
  const read = system.status === 'ready' || system.summaryStatus === 'ready'
  return read && !count.value && (!system.lineup || system.health?.gateway.state === 'unreachable' || !!signIn.value)
})
const setupLine = computed(() => {
  if (!system.lineup) return 'nothing can run yet: no models are seated.'
  if (system.health?.gateway.state === 'unreachable') return 'nothing can run yet: the model gateway does not answer.'
  const n = signIn.value?.seats ?? 0
  return `${n} ${n === 1 ? 'seat waits' : 'seats wait'} on your ${signIn.value?.name} sign-in, and a panel short of seats stops.`
})
const youState = computed(() =>
  !known.value && !count.value ? 'pending' : unread.value && !count.value ? 'unread' : setupWaits.value ? 'setup' : count.value ? 'has' : 'empty',
)
const youLabel = computed(() => ({
  pending: 'Checking what waits on you',
  unread: 'What waits on you could not be read. Show more',
  setup: 'Setup waits on you. Show what is left',
  has: `${count.value} waiting on you. Show them`,
  empty: 'Nothing waits on you',
})[youState.value])
const atWork = computed(() => [
  ...runs.active.map((r) => ({ id: r.runId, title: r.title, since: r.startedAt, to: { name: 'run', params: { runId: r.runId } } })),
  ...runs.held.map((h) => ({ id: h.id, title: h.title, since: h.since, to: h.to })),
  ...waiting.working.map((w) => ({ id: w.id, title: w.title, since: w.since ?? null, to: w.to })),
])
const machWord = computed(() => (connection.lost ? 'Out of touch' : atWork.value.length ? `${atWork.value.length} at work` : 'Machines idle'))
const machShort = computed(() => (connection.lost ? 'Off' : atWork.value.length ? String(atWork.value.length) : 'Idle'))
const themeLabel = computed(() => (theme.isDark() ? 'Switch to light theme' : 'Switch to dark theme'))
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘K' : 'Ctrl K'

watch(() => apps.nav, () => load(true))
watch(() => route.fullPath, () => {
  youOpen.value = false
  machOpen.value = false
  load()
})
// Reads every 30 s, every 5 s while machines are at work, so a run's finish
// shows within a beat of it happening.
const poll = () => {
  timer = setTimeout(async () => {
    if (document.visibilityState === 'visible') await waiting.load(true)
    poll()
  }, atWork.value.length ? 5000 : 30000)
}
// A tab out of sight skips its reads, so coming back reads at once instead of
// showing what it last saw until the next beat. The store's own freshness
// window keeps quick tab switches from asking again.
function onVisible(): void {
  if (document.visibilityState !== 'visible') return
  load()
  if (timer) clearTimeout(timer)
  poll()
}
onMounted(() => {
  // Boot has already asked; this joins that read, or finds it fresh.
  load()
  poll()
  document.addEventListener('visibilitychange', onVisible)
})
onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
  document.removeEventListener('visibilitychange', onVisible)
})
</script>

<template>
  <header class="drive">
    <button type="button" class="tool burger" aria-label="Open navigation" @click="$emit('openNav')"><PIcon name="menu" :size="20" /></button>
    <RouterLink to="/" class="brand" aria-label="ProtoNeo home"><ProtoNeoMark /></RouterLink>
    <button type="button" class="jump" aria-label="Jump to a place, a run or a setting" aria-keyshortcuts="Control+K Meta+K" @click="$emit('openPalette')">
      <PIcon name="search" :size="16" />
      <span class="ph">Jump to a place, a run or a setting</span>
      <kbd aria-hidden="true" :data-key="mod" />
    </button>

    <div class="status">
      <PPopover v-model:open="machOpen" width="380px">
        <template #trigger>
          <button type="button" :class="['mach', { busy: atWork.length && !connection.lost, lost: connection.lost }]" :aria-label="`${machWord}. What the machines are doing`">
            <span class="nib" aria-hidden="true" /><span class="word">{{ machWord }}</span><span class="short" aria-hidden="true">{{ machShort }}</span>
          </button>
        </template>
        <div class="pop">
          <p class="pop-h"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />What the machines are doing</p>
          <p v-if="connection.lost" class="none">
            The server does not answer, so this is as it was last read.
            <button type="button" class="again" @click="connection.retry()">Ask now</button>
          </p>
          <ul v-if="atWork.length" class="list">
            <li v-for="w in atWork.slice(0, 6)" :key="w.id">
              <RouterLink :to="w.to" class="row"><PWorking inline :label="w.title" :since="w.since" /></RouterLink>
            </li>
          </ul>
          <p v-else-if="!connection.lost" class="none">Nothing is at work. A run you start shows here while it works, and you can leave the page.</p>
          <RouterLink to="/runs" class="all">All runs <PIcon name="right" :size="14" /></RouterLink>
        </div>
      </PPopover>

      <PPopover v-model:open="youOpen" width="400px">
        <template #trigger>
          <!-- One button for every state: the popover anchors to the element it first saw. -->
          <button type="button" :class="['you', youState]" :aria-label="youLabel">
            <template v-if="youState === 'pending'"><span class="n" aria-hidden="true">·</span>{{ ' ' }}<span class="word">Checking</span></template>
            <template v-else-if="youState === 'unread'"><span class="n" aria-hidden="true">–</span>{{ ' ' }}<span class="word">Unread</span></template>
            <template v-else-if="youState === 'setup'">
              <span class="ring pn-waiting-ring" aria-hidden="true" />
              <span class="n">Setup</span>{{ ' ' }}<span class="word">waits on you</span>
            </template>
            <template v-else>
              <span v-if="count" class="ring pn-waiting-ring" aria-hidden="true" />
              <PIcon v-else class="clear" name="check" :size="14" />
              <span class="n"><span :key="count" :class="['tick', tick]">{{ count || 'Nothing' }}</span></span>{{ ' ' }}<span class="word">{{ count ? 'waiting on you' : 'waits on you' }}</span>
            </template>
          </button>
        </template>
        <div class="pop">
          <p class="pop-h you-h"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Waiting on you</p>
          <ol v-if="count" class="list all-of" :aria-label="`${count} waiting on you`">
            <li v-for="i in waiting.items" :key="i.id">
              <RouterLink :to="i.to" class="row item">
                <span class="w">{{ placeOf(i) }}</span>
                <span :class="['t', { 'pn-source-title': i.sourceTitle }]">{{ i.title }}</span>
                <span class="a">{{ i.action }}<PIcon name="right" :size="13" /></span>
              </RouterLink>
            </li>
          </ol>
          <p v-else-if="!known" class="none">Checking what waits on you.</p>
          <p v-else-if="unread" class="none">
            What waits on you could not be read{{ connection.lost ? ': the server does not answer' : '' }}. Nothing is lost; it shows here once it reads.
          </p>
          <p v-else-if="setupWaits" class="none">
            No machine is waiting on a decision, but {{ setupLine }}
          </p>
          <p v-else class="none">Nothing waits on you. When a machine needs your decision, it shows here first.</p>
          <RouterLink v-if="setupWaits" to="/setup" class="all">Open the setup guide <PIcon name="right" :size="14" /></RouterLink>
          <RouterLink v-else to="/" class="all">Open Home <PIcon name="right" :size="14" /></RouterLink>
        </div>
      </PPopover>

      <span class="sep" aria-hidden="true" />
      <button type="button" class="tool wide-only" aria-label="Keyboard shortcuts (?)" title="Keyboard shortcuts (?)" @click="$emit('openShortcuts')"><PIcon name="keyboard" :size="17" /></button>
      <button type="button" class="tool" :aria-label="themeLabel" :title="themeLabel" @click="theme.toggle()"><PIcon :name="theme.isDark() ? 'sun' : 'moon'" :size="17" /></button>
    </div>
  </header>
</template>

<style scoped src="./drive-bar.css"></style>
