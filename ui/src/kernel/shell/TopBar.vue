<script setup lang="ts">
import { LEGACY_PREFIX } from '../paths'
import type { NavApp } from './registry'
import AppIcon from './AppIcon.vue'

defineProps<{ apps: readonly NavApp[] }>()
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="brand">ProtoNeo</RouterLink>
    <nav class="nav" aria-label="Applications">
      <template v-for="app in apps" :key="app.name">
        <RouterLink v-if="app.to" :to="app.to" class="nav-link" active-class="is-active">
          <AppIcon :name="app.icon" />
          <span>{{ app.label }}</span>
        </RouterLink>
      </template>
    </nav>
    <a :href="`${LEGACY_PREFIX}/`" class="nav-link legacy">
      <AppIcon name="legacy" />
      <span>Legacy UI</span>
    </a>
  </header>
</template>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: var(--pn-space-5);
  height: var(--pn-topbar-height);
  padding: 0 var(--pn-space-5);
  background: var(--pn-surface);
  border-bottom: 1px solid var(--pn-border);
}

.brand {
  font-weight: 600;
  font-size: 15px;
  color: var(--pn-text);
  text-decoration: none;
}

.nav {
  display: flex;
  align-items: center;
  gap: var(--pn-space-1);
  flex: 1;
  min-width: 0;
}

.nav-link {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  padding: var(--pn-space-1) var(--pn-space-3);
  border-radius: var(--pn-radius);
  color: var(--pn-text-muted);
  text-decoration: none;
}

.nav-link:hover {
  color: var(--pn-text);
  background: var(--pn-surface-muted);
}

.nav-link.is-active {
  color: var(--pn-accent);
  background: var(--pn-accent-soft);
}

.legacy {
  font-size: 13px;
}
</style>
