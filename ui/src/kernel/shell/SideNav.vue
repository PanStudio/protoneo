<script setup lang="ts">
import { LEGACY_PREFIX } from '../paths'
import { useThemeStore } from '../stores/theme'
import PIcon from '../ui/PIcon.vue'
import type { NavApp } from './registry'

defineProps<{ apps: readonly NavApp[] }>()
defineEmits<{ navigate: [] }>()
const theme = useThemeStore()

const kernelLinks = [
  { label: 'Runs', to: '/runs', icon: 'runs' },
  { label: 'Sources', to: '/sources', icon: 'source' },
]
</script>

<template>
  <nav class="side" aria-label="Main">
    <RouterLink to="/" class="brand" @click="$emit('navigate')">
      <span class="mark" aria-hidden="true"><span /></span>
      <span>ProtoNeo</span>
    </RouterLink>

    <div class="group">
      <RouterLink to="/" class="item" exact-active-class="is-active" @click="$emit('navigate')"><PIcon name="home" />Home</RouterLink>
    </div>

    <template v-for="app in apps" :key="app.name">
      <div class="group">
        <div class="pn-label heading">{{ app.label }}</div>
        <template v-if="app.links.length">
          <RouterLink
            v-for="link in app.links"
            :key="link.to"
            :to="link.to"
            class="item"
            active-class="is-active"
            @click="$emit('navigate')"
          >
            <PIcon :name="link.icon" />{{ link.label }}
          </RouterLink>
        </template>
        <RouterLink v-else-if="app.to" :to="app.to" class="item" active-class="is-active" @click="$emit('navigate')">
          <PIcon :name="app.icon" />{{ app.label }}
        </RouterLink>
      </div>
    </template>

    <div class="group">
      <div class="pn-label heading">Platform</div>
      <RouterLink
        v-for="link in kernelLinks"
        :key="link.to"
        :to="link.to"
        class="item"
        active-class="is-active"
        @click="$emit('navigate')"
      >
        <PIcon :name="link.icon" />{{ link.label }}
      </RouterLink>
      <RouterLink to="/settings" class="item" active-class="is-active" @click="$emit('navigate')">
        <PIcon name="settings" />Settings
      </RouterLink>
    </div>

    <div class="foot">
      <button type="button" class="item" @click="theme.toggle()">
        <PIcon :name="theme.isDark() ? 'sun' : 'moon'" />{{ theme.isDark() ? 'Light theme' : 'Dark theme' }}
      </button>
      <a :href="`${LEGACY_PREFIX}/`" class="item faint"><PIcon name="legacy" />Legacy UI</a>
    </div>
  </nav>
</template>

<style scoped>
.side {
  display: flex;
  flex-direction: column;
  gap: 20px;
  height: 100%;
  padding: 18px 12px 14px;
  overflow-y: auto;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 8px;
  font-weight: 600;
  font-size: 15px;
  letter-spacing: -0.01em;
  color: var(--pn-text);
  text-decoration: none;
}

.mark {
  position: relative;
  width: 16px;
  height: 16px;
  background: var(--pn-text);
}

.mark span {
  position: absolute;
  right: -4px;
  bottom: -4px;
  width: 8px;
  height: 8px;
  background: var(--pn-signal);
}

.group {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.heading {
  padding: 0 8px 6px;
}

.item {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 32px;
  padding: 0 8px;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 400 var(--pn-text-md) var(--pn-font);
  text-decoration: none;
  text-align: left;
  cursor: pointer;
}

.item:hover {
  color: var(--pn-text);
  background: var(--pn-surface-muted);
  text-decoration: none;
}

.item.is-active {
  color: var(--pn-text);
  font-weight: 600;
  background: var(--pn-surface-muted);
  box-shadow: inset 2px 0 0 var(--pn-text);
}

.foot {
  margin-top: auto;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.faint {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}
</style>
