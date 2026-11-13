<script setup lang="ts">
// The sidebar lists places only (spec 08, section 4): Home, each app's places,
// then the platform. "New …" actions live in page headers. One link may carry a
// badge: the count of items waiting for you. The foot holds readiness and the
// theme toggle. As a rail it shows icons only, with names in tooltips.
import { computed, onMounted, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { nodesOf } from '../settings/adapters'
import { useSystemStore } from '../stores/system'
import { useThemeStore } from '../stores/theme'
import PIcon from '../ui/PIcon.vue'
import type { AppNavLink, NavApp } from './registry'
import ProtoNeoMark from './ProtoNeoMark.vue'
import ProtoNeoWordmark from './ProtoNeoWordmark.vue'

const props = defineProps<{ apps: readonly NavApp[]; rail?: boolean }>()
defineEmits<{ navigate: []; toggleRail: []; openPalette: []; openShortcuts: [] }>()
const theme = useThemeStore()
const system = useSystemStore()
const route = useRoute()

const platform: AppNavLink[] = [
  { label: 'Runs', to: '/runs', icon: 'runs' },
  { label: 'Sources', to: '/sources', icon: 'source' },
  { label: 'Settings', to: '/settings', icon: 'settings' },
]
const groups = computed(() => [
  ...props.apps.map((a) => ({ key: a.name, label: a.label, links: a.links.length ? a.links : a.to ? [{ label: a.label, to: a.to, icon: a.icon }] : [] })),
  { key: 'platform', label: 'Platform', links: platform },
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

const ready = computed(() => {
  const s = system.status === 'ready' ? 'ready' : system.summaryStatus
  if (s === 'idle' || s === 'loading') return { tone: 'idle', text: 'Checking setup' }
  if (s === 'error' || system.status === 'error') return { tone: 'bad', text: 'Setup not readable' }
  const gateway = system.health?.gateway.state
  if (gateway === 'unreachable' || !system.lineup) return { tone: 'bad', text: 'Needs attention' }
  const n = nodesOf(system.lineup).length
  return { tone: gateway === 'degraded' ? 'warn' : 'ok', text: `Ready · ${n} ${n === 1 ? 'node' : 'nodes'}` }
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

const themeLabel = computed(() => (theme.isDark() ? 'Switch to light theme' : 'Switch to dark theme'))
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
      <button
        type="button"
        class="item jump"
        :title="compact ? 'Jump to… (Ctrl+K)' : undefined"
        :aria-label="compact ? 'Jump to… (command palette)' : undefined"
        @click="$emit('openPalette')"
      >
        <PIcon name="search" />
        <span class="name">Jump to…</span>
        <kbd v-if="!compact" class="jump-kbd" aria-hidden="true">⌘K</kbd>
      </button>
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
      <RouterLink :to="{ name: 'settings' }" class="ready" :title="ready.text" :aria-label="`${ready.text}. Open settings`" @click="$emit('navigate')">
        <span :class="['dot', `is-${ready.tone}`]" aria-hidden="true" /><span class="name">{{ ready.text }}</span>
      </RouterLink>
      <div class="foot-actions">
        <button type="button" class="theme" aria-label="Keyboard shortcuts (?)" title="Keyboard shortcuts (?)" @click="$emit('openShortcuts')">
          <PIcon name="keyboard" :size="15" />
        </button>
        <button type="button" class="theme" :aria-label="themeLabel" :title="themeLabel" @click="theme.toggle()">
          <PIcon :name="theme.isDark() ? 'sun' : 'moon'" :size="16" />
        </button>
      </div>
    </div>
  </nav>
</template>

<style scoped src="./side-nav.css"></style>
