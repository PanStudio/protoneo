<script setup lang="ts">
// The sidebar lists places only (spec 09, shell): Home, each app's places, then
// the workbench underneath them. Jump, the theme and what waits on you live in
// the drive bar. One link may carry a badge: the count waiting for you. The foot
// says whether this machine is ready. As a rail it shows icons, names in tooltips.
import { computed, onMounted, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { nodesOf } from '../settings/adapters'
import { useConnectionStore, useOnReconnect } from '../stores/connection'
import { useSystemStore } from '../stores/system'
import PIcon from '../ui/PIcon.vue'
import type { AppNavLink, NavApp } from './registry'
import ProtoNeoMark from './ProtoNeoMark.vue'
import ProtoNeoWordmark from './ProtoNeoWordmark.vue'

const props = defineProps<{ apps: readonly NavApp[]; rail?: boolean }>()
defineEmits<{ navigate: []; toggleRail: [] }>()
const system = useSystemStore()
const connection = useConnectionStore()
const route = useRoute()

const platform: AppNavLink[] = [
  { label: 'Runs', to: '/runs', icon: 'runs' },
  { label: 'Sources', to: '/sources', icon: 'source' },
  { label: 'Settings', to: '/settings', icon: 'settings' },
]
const groups = computed(() => [
  ...props.apps.map((a) => ({ key: a.name, label: a.label, links: a.links.length ? a.links : a.to ? [{ label: a.label, to: a.to, icon: a.icon }] : [] })),
  { key: 'platform', label: 'Workbench', links: platform },
])

const badges = shallowRef<Record<string, number | null>>({})
let lastBadges = 0
async function loadBadges(force = false): Promise<void> {
  if (!force && Date.now() - lastBadges < 15000) return
  lastBadges = Date.now()
  const hooked = props.apps.flatMap((a) => a.links).filter((l) => l.badge)
  const counts = await Promise.all(hooked.map((l) => l.badge!().catch(() => null)))
  badges.value = Object.fromEntries(hooked.map((l, i) => [l.to, counts[i] ?? null]))
}
watch(() => props.apps, () => void loadBadges(true))
watch(() => route.fullPath, () => void loadBadges())
useOnReconnect(() => loadBadges(true))

const ready = computed(() => {
  if (connection.lost) return { tone: 'warn', text: 'Server not answering', to: '/settings' }
  const s = system.status === 'ready' ? 'ready' : system.summaryStatus
  if (s === 'idle' || s === 'loading') return { tone: 'idle', text: 'Checking setup', to: '/settings' }
  if (s === 'error' || system.status === 'error') return { tone: 'bad', text: 'Setup not readable', to: '/settings' }
  const gateway = system.health?.gateway.state
  // Name what is wrong and go where it is fixed, not "needs attention".
  if (!system.lineup) return { tone: 'bad', text: 'No models seated', to: '/setup' }
  if (gateway === 'unreachable') return { tone: 'bad', text: 'Model gateway down', to: '/settings/endpoints' }
  const n = nodesOf(system.lineup).length
  return { tone: gateway === 'degraded' ? 'warn' : 'ok', text: `Ready · ${n} ${n === 1 ? 'node' : 'nodes'}`, to: '/settings' }
})

onMounted(() => {
  if (system.status === 'idle' && system.summaryStatus === 'idle') void system.loadSummary()
  if (props.apps.length) void loadBadges(true)
})

// The deepest link containing the current path is the active place.
const active = computed(() => {
  const path = route.path
  let best = ''
  for (const g of groups.value)
    for (const l of g.links) if ((path === l.to || path.startsWith(l.to + '/')) && l.to.length > best.length) best = l.to
  return best
})

const compact = computed(() => props.rail === true)
</script>

<template>
  <nav :class="['side', { rail: compact }]" aria-label="Main">
    <div class="top">
      <RouterLink to="/" class="brand" :title="compact ? 'ProtoNeo home' : undefined" @click="$emit('navigate')">
        <ProtoNeoMark />
        <ProtoNeoWordmark class="name" />
      </RouterLink>
      <button
        type="button"
        class="collapse"
        :aria-label="compact ? 'Expand the sidebar' : 'Collapse the sidebar'"
        :title="compact ? 'Expand the sidebar' : 'Collapse the sidebar'"
        @click="$emit('toggleRail')"
      >
        <PIcon :name="compact ? 'right' : 'left'" :size="16" />
      </button>
    </div>

    <div class="group">
      <RouterLink to="/" class="item" exact-active-class="is-active" :title="compact ? 'Home' : undefined" @click="$emit('navigate')">
        <PIcon name="home" /><span class="name">Home</span>
      </RouterLink>
    </div>

    <div v-for="g in groups" :key="g.key" class="group">
      <div class="pn-label heading">{{ g.label }}</div>
      <RouterLink
        v-for="link in g.links"
        :key="link.to"
        :to="link.to"
        :class="['item', { 'is-active': active === link.to }]"
        :aria-current="active === link.to ? 'page' : undefined"
        :title="compact ? link.label : undefined"
        @click="$emit('navigate')"
      >
        <PIcon :name="link.icon" /><span class="name">{{ link.label }}</span>
        <span v-if="badges[link.to]" class="badge pn-num" :aria-label="`${badges[link.to]} waiting for you`">{{ badges[link.to] }}</span>
      </RouterLink>
    </div>

    <div class="foot">
      <RouterLink :to="ready.to" class="ready" :title="ready.text" :aria-label="`${ready.text}. ${ready.to === '/setup' ? 'Open the setup guide' : 'Open settings'}`" @click="$emit('navigate')">
        <span :class="['dot', `is-${ready.tone}`]" aria-hidden="true" /><span class="name">{{ ready.text }}</span>
      </RouterLink>
    </div>
  </nav>
</template>

<style scoped src="./side-nav.css"></style>
