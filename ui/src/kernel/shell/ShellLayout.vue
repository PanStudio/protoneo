<script setup lang="ts">
import { onMounted } from 'vue'
import { useAppsStore } from '../stores/apps'
import TopBar from './TopBar.vue'

const appsStore = useAppsStore()

onMounted(() => {
  if (appsStore.status === 'idle') void appsStore.load()
})
</script>

<template>
  <div class="shell">
    <TopBar :apps="appsStore.nav" />
    <main class="main">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.main {
  flex: 1;
  width: 100%;
  max-width: 1200px;
  margin: 0 auto;
  padding: var(--pn-space-6) var(--pn-space-5);
}
</style>
