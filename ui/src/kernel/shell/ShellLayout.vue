<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAppsStore } from '../stores/apps'
import PIcon from '../ui/PIcon.vue'
import PToaster from '../ui/PToaster.vue'
import SideNav from './SideNav.vue'
import ProtoNeoMark from './ProtoNeoMark.vue'

const appsStore = useAppsStore()
const route = useRoute()
const drawer = ref(false)

onMounted(() => {
  if (appsStore.status === 'idle') void appsStore.load()
})
watch(() => route.fullPath, () => (drawer.value = false))
</script>

<template>
  <div class="shell">
    <aside :class="['sidebar', { open: drawer }]">
      <SideNav :apps="appsStore.nav" @navigate="drawer = false" />
    </aside>
    <div v-if="drawer" class="scrim" @click="drawer = false" />
    <div class="column">
      <header class="mobilebar">
        <button type="button" class="burger" aria-label="Open navigation" @click="drawer = true">
          <PIcon name="menu" :size="20" />
        </button>
        <RouterLink to="/" class="brand"><ProtoNeoMark /><span>ProtoNeo</span></RouterLink>
      </header>
      <main class="main">
        <RouterView />
      </main>
    </div>
    <PToaster />
  </div>
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: var(--pn-sidebar-width) minmax(0, 1fr);
  min-height: 100vh;
}

.sidebar {
  position: sticky;
  top: 0;
  height: 100vh;
  border-right: 1px solid var(--pn-border);
  background: var(--pn-bg);
}

.column {
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.mobilebar {
  display: none;
}

.scrim {
  display: none;
}

@media (max-width: 900px) {
  .shell {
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
    background: var(--pn-surface);
  }

  .sidebar.open {
    transform: none;
    box-shadow: var(--pn-shadow);
  }

  .scrim {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 40;
    background: rgba(10, 10, 11, 0.4);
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
    border-bottom: 1px solid var(--pn-border);
    background: var(--pn-bg);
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
    display: inline-flex;
    align-items: center;
    gap: 8px;
    text-decoration: none;
    font-weight: 600;
    color: var(--pn-text);
  }
}
</style>
