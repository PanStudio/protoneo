<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { provideSourceNoun } from '../record/verify'
import { useKernelServices } from '../services'
import { useAppsStore } from '../stores/apps'
import { useNavStore } from '../stores/nav'
import PIcon from '../ui/PIcon.vue'
import PToaster from '../ui/PToaster.vue'
import { useCommandsStore } from './commands'
import ProtoNeoMark from './ProtoNeoMark.vue'
import ProtoNeoWordmark from './ProtoNeoWordmark.vue'
import { useShortcutsStore } from './shortcuts'
import SideNav from './SideNav.vue'

const CommandPalette = defineAsyncComponent(() => import('./CommandPalette.vue'))
const ShortcutsDialog = defineAsyncComponent(() => import('./ShortcutsDialog.vue'))

const { apps: appRegistry } = useKernelServices()
const appsStore = useAppsStore()
const route = useRoute()
const router = useRouter()
const nav = useNavStore()
const commands = useCommandsStore()
const shortcuts = useShortcutsStore()
const drawer = ref(false)
const cleanups: (() => void)[] = []
let appCleanups: (() => void)[] = []

// Quote checks name the source the way the current app does (sourceNoun on its entry).
provideSourceNoun(() => {
  const app = appsStore.nav.find((a) => a.to && (route.path === a.to || route.path.startsWith(a.to + '/')))
  return app?.sourceNoun ?? 'source'
})
const rail = computed(() => nav.rail)
// Workspaces (a source open on the desk) run edge to edge; every other place is a sheet.
const workspace = computed(() => route.meta.workspace === true)

onMounted(() => {
  if (appsStore.status === 'idle') void appsStore.load()
  const modLabel = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘K' : 'Ctrl+K'
  cleanups.push(
    shortcuts.register({
      id: 'shell:palette',
      keys: 'mod+k',
      display: modLabel,
      label: 'Open command palette',
      group: 'General',
      allowInInputs: true,
      run: () => commands.toggle(),
    }),
    shortcuts.register({
      id: 'shell:help',
      keys: '?',
      display: '?',
      label: 'Show keyboard shortcuts',
      group: 'General',
      run: () => {
        shortcuts.helpOpen = !shortcuts.helpOpen
      },
    }),
    shortcuts.register({
      id: 'nav:home',
      keys: 'g h',
      display: 'G H',
      label: 'Go to Home',
      group: 'Navigation',
      run: () => void router.push('/'),
    }),
    shortcuts.register({
      id: 'nav:runs',
      keys: 'g r',
      display: 'G R',
      label: 'Go to Runs',
      group: 'Navigation',
      run: () => void router.push('/runs'),
    }),
    shortcuts.register({
      id: 'nav:sources',
      keys: 'g s',
      display: 'G S',
      label: 'Go to Sources',
      group: 'Navigation',
      run: () => void router.push('/sources'),
    }),
    shortcuts.register({
      id: 'nav:settings',
      keys: 'g ,',
      display: 'G ,',
      label: 'Go to Settings',
      group: 'Navigation',
      run: () => void router.push('/settings'),
    }),
  )
})

watch(
  () => appsStore.nav,
  (list) => {
    for (const fn of appCleanups) fn()
    appCleanups = []
    list.forEach((app, idx) => {
      const cmdProvider = appRegistry.find((e) => e.name === app.name)?.commands
      if (cmdProvider) {
        appCleanups.push(commands.register(`app:${app.name}`, cmdProvider))
      }
      if (app.to && idx < 9) {
        const n = idx + 1
        appCleanups.push(
          shortcuts.register({
            id: `app:nav:${app.name}`,
            keys: `g ${n}`,
            display: `G ${n}`,
            label: `Go to ${app.links[0]?.label ?? app.label}`,
            group: 'Navigation',
            run: () => void router.push(app.to!),
          }),
        )
      }
    })
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  for (const fn of cleanups) fn()
  for (const fn of appCleanups) fn()
})
watch(() => route.fullPath, () => (drawer.value = false))
watch(() => route.meta.workspace === true, (w) => nav.enter(w), { immediate: true })
</script>

<template>
  <div :class="['shell', { 'is-rail': rail, 'is-workspace': workspace }]">
    <aside :class="['sidebar', { open: drawer }]">
      <SideNav
        :apps="appsStore.nav"
        :rail="rail"
        @navigate="drawer = false"
        @toggle-rail="nav.toggle()"
        @open-palette="commands.show()"
        @open-shortcuts="shortcuts.helpOpen = true"
      />
    </aside>
    <div v-if="drawer" class="scrim" @click="drawer = false" />
    <div class="column">
      <header class="mobilebar">
        <button type="button" class="burger" aria-label="Open navigation" @click="drawer = true">
          <PIcon name="menu" :size="20" />
        </button>
        <RouterLink to="/" class="brand" aria-label="ProtoNeo home"><ProtoNeoMark /><ProtoNeoWordmark /></RouterLink>
        <button type="button" class="burger jump-mobile" aria-label="Open command palette" @click="commands.show()">
          <PIcon name="search" :size="18" />
        </button>
      </header>
      <main class="main">
        <RouterView />
      </main>
    </div>
    <CommandPalette v-if="commands.open" />
    <ShortcutsDialog v-if="shortcuts.helpOpen" />
    <PToaster />
  </div>
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: var(--pn-sidebar-width) minmax(0, 1fr);
  min-height: 100vh;
  background: var(--pn-desk);
  transition: grid-template-columns var(--pn-dur-2) var(--pn-ease);
}

.shell.is-rail {
  grid-template-columns: var(--pn-rail-width) minmax(0, 1fr);
}

.sidebar {
  position: sticky;
  top: 0;
  height: 100vh;
  background: var(--pn-desk);
}

.column {
  min-width: 0;
  display: flex;
  flex-direction: column;
  padding: var(--pn-shell-gap) var(--pn-shell-gap) var(--pn-shell-gap) 0;
}

/* The sheet: every page is paper lying on the desk. */
.main {
  container: shell-main / inline-size;
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  border-radius: var(--pn-radius-md);
  background: var(--pn-bg);
  box-shadow: var(--pn-shadow-sheet);
}

.is-workspace .column {
  --pn-shell-gap: 0px;
}

.is-workspace .main {
  border-radius: 0;
  box-shadow: -1px 0 0 var(--pn-border);
}

.mobilebar {
  display: none;
}

.scrim {
  display: none;
}

@media (max-width: 900px) {
  .shell,
  .shell.is-rail {
    grid-template-columns: minmax(0, 1fr);
  }

  .sidebar {
    position: fixed;
    z-index: 50;
    left: 0;
    top: 0;
    width: min(280px, 85vw);
    transform: translateX(-100%);
    transition: transform 180ms var(--pn-ease);
    background: var(--pn-desk);
  }

  .sidebar.open {
    transform: none;
    box-shadow: var(--pn-shadow-float);
  }

  .scrim {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 40;
    background: var(--pn-veil);
  }

  .mobilebar {
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    gap: 8px;
    height: 56px;
    padding: 0 12px;
    padding-top: env(safe-area-inset-top, 0px);
    background: var(--pn-desk);
  }

  .column {
    --pn-shell-gap: 0px;
  }

  .main {
    border-radius: 0;
    box-shadow: 0 -1px 0 var(--pn-border);
  }

  .burger {
    display: grid;
    place-items: center;
    width: 42px;
    height: 42px;
    border: 0;
    background: none;
    color: var(--pn-text);
    cursor: pointer;
  }

  .brand {
    --pn-mark-size: 24px;
    --pn-wordmark-size: 18px;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    text-decoration: none;
    color: var(--pn-text);
  }

  .jump-mobile {
    margin-left: auto;
  }
}
</style>
