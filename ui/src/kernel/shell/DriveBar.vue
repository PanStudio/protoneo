<script setup lang="ts">
// The drive bar (spec 09, shell): on every page, what waits on you and what the
// machines are doing, so you never go looking. Your count is the one filled ink
// object in the chrome; the machines' count is pencil. Apps list their own
// waiting items; runs an app owns are not counted twice.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useRunsStore } from '../stores/runs'
import { useThemeStore } from '../stores/theme'
import PIcon from '../ui/PIcon.vue'
import PPopover from '../ui/PPopover.vue'
import PWorking from '../ui/PWorking.vue'
import ProtoNeoMark from './ProtoNeoMark.vue'
import type { AppWaitingItem, NavApp } from './registry'

const props = defineProps<{ apps: readonly NavApp[] }>()
defineEmits<{ openPalette: []; openShortcuts: []; openNav: [] }>()
const runs = useRunsStore()
const theme = useThemeStore()
const route = useRoute()

const items = shallowRef<AppWaitingItem[]>([])
const youOpen = ref(false)
const machOpen = ref(false)
let last = 0
let timer: ReturnType<typeof setInterval> | null = null

async function load(force = false): Promise<void> {
  if (!force && Date.now() - last < 15000) return
  last = Date.now()
  const hooks = props.apps.filter((a) => a.waiting)
  const lists = await Promise.all(hooks.map((a) => a.waiting!().catch(() => [] as AppWaitingItem[])))
  items.value = lists.flat()
  await Promise.all([runs.loadWaiting(), runs.loadActive()])
}

const owned = computed(() => new Set(props.apps.filter((a) => a.waiting).map((a) => a.name)))
const runsWaiting = computed(() => runs.waiting.filter((r) => !owned.value.has(r.app)))
const count = computed(() => items.value.length + runsWaiting.value.length)
const atWork = computed(() => runs.active)
const machWord = computed(() => (atWork.value.length ? `${atWork.value.length} at work` : 'Machines idle'))
const themeLabel = computed(() => (theme.isDark() ? 'Switch to light theme' : 'Switch to dark theme'))
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘K' : 'Ctrl K'

watch(() => props.apps, () => void load(true))
watch(() => route.fullPath, () => {
  youOpen.value = false
  machOpen.value = false
  void load()
})
onMounted(() => {
  void load(true)
  timer = setInterval(() => document.visibilityState === 'visible' && void load(true), 30000)
})
onBeforeUnmount(() => timer && clearInterval(timer))
</script>

<template>
  <header class="drive">
    <button type="button" class="tool burger" aria-label="Open navigation" @click="$emit('openNav')"><PIcon name="menu" :size="20" /></button>
    <RouterLink to="/" class="brand" aria-label="ProtoNeo home"><ProtoNeoMark /></RouterLink>
    <button type="button" class="jump" aria-label="Jump to a place, a run or a setting" @click="$emit('openPalette')">
      <PIcon name="search" :size="16" />
      <span class="ph">Jump to a place, a run or a setting</span>
      <kbd aria-hidden="true">{{ mod }}</kbd>
    </button>

    <div class="status">
      <PPopover v-model:open="machOpen" width="380px">
        <template #trigger>
          <button type="button" :class="['mach', { busy: atWork.length }]" :aria-label="`${machWord}. What the machines are doing`">
            <span class="nib" aria-hidden="true" /><span class="word">{{ machWord }}</span>
          </button>
        </template>
        <div class="pop">
          <p class="pop-h"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />What the machines are doing</p>
          <ul v-if="atWork.length" class="list">
            <li v-for="r in atWork.slice(0, 6)" :key="r.runId">
              <RouterLink :to="{ name: 'run', params: { runId: r.runId } }" class="row"><PWorking inline :label="r.title" :since="r.startedAt" /></RouterLink>
            </li>
          </ul>
          <p v-else class="none">Nothing is at work. A run you start shows here while it works, and you can leave the page.</p>
          <RouterLink to="/runs" class="all">All runs <PIcon name="right" :size="14" /></RouterLink>
        </div>
      </PPopover>

      <PPopover v-model:open="youOpen" width="400px">
        <template #trigger>
          <button type="button" :class="['you', { has: count }]" :aria-label="count ? `${count} waiting on you. Show them` : 'Nothing waits on you'">
            <span v-if="count" class="ring pn-waiting-ring" aria-hidden="true" />
            <span class="n">{{ count || 'Nothing' }}</span><span class="word">{{ count ? 'waiting on you' : 'waits on you' }}</span>
          </button>
        </template>
        <div class="pop">
          <p class="pop-h you-h"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Waiting on you</p>
          <ol v-if="count" class="list">
            <li v-for="i in items.slice(0, 7)" :key="i.id">
              <RouterLink :to="i.to" class="row item">
                <span :class="['t', { 'pn-source-title': i.sourceTitle }]">{{ i.title }}</span>
                <span class="a">{{ i.action }}<PIcon name="right" :size="13" /></span>
              </RouterLink>
            </li>
            <li v-for="r in runsWaiting.slice(0, 4)" :key="r.runId">
              <RouterLink :to="{ name: 'run', params: { runId: r.runId } }" class="row item">
                <span class="t">{{ r.title }}</span><span class="a">Answer the run<PIcon name="right" :size="13" /></span>
              </RouterLink>
            </li>
          </ol>
          <p v-else class="none">Nothing waits on you. When a machine needs your decision, it shows here first.</p>
          <RouterLink to="/" class="all">Open Home <PIcon name="right" :size="14" /></RouterLink>
        </div>
      </PPopover>

      <span class="sep" aria-hidden="true" />
      <button type="button" class="tool wide-only" aria-label="Keyboard shortcuts (?)" title="Keyboard shortcuts (?)" @click="$emit('openShortcuts')"><PIcon name="keyboard" :size="17" /></button>
      <button type="button" class="tool" :aria-label="themeLabel" :title="themeLabel" @click="theme.toggle()"><PIcon :name="theme.isDark() ? 'sun' : 'moon'" :size="17" /></button>
    </div>
  </header>
</template>

<style scoped src="./drive-bar.css"></style>
