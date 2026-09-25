<script setup lang="ts">
import { useToastsStore } from '../stores/toasts'
import PIcon from './PIcon.vue'

const toasts = useToastsStore()
const icons = { info: 'info', ok: 'check', bad: 'alert' } as const
</script>

<template>
  <div class="pn-toaster" aria-live="polite">
    <TransitionGroup name="toast">
      <div v-for="t in toasts.items" :key="t.id" :class="['toast', `tone-${t.tone}`]" role="status">
        <PIcon :name="icons[t.tone]" :size="16" />
        <span class="text">{{ t.text }}</span>
        <button type="button" class="x" aria-label="Dismiss" @click="toasts.dismiss(t.id)">
          <PIcon name="close" :size="14" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.pn-toaster {
  position: fixed;
  right: 16px;
  bottom: calc(16px + env(safe-area-inset-bottom, 0px));
  z-index: 100;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: min(420px, calc(100vw - 32px));
}

.toast {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 16px 18px;
  background: var(--pn-text);
  color: var(--pn-on-strong);
  box-shadow: var(--pn-shadow);
  font-size: var(--pn-text-sm);
}

.tone-ok :first-child {
  color: var(--pn-ok);
}

.tone-bad {
  background: var(--pn-danger);
  color: var(--pn-on-strong);
}

.text {
  flex: 1;
}

.x {
  border: 0;
  background: none;
  color: inherit;
  opacity: 0.7;
  cursor: pointer;
  min-width: 32px;
  min-height: 32px;
  padding: 4px;
}

.toast-enter-active,
.toast-leave-active {
  transition:
    opacity 160ms var(--pn-ease),
    transform 160ms var(--pn-ease);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
</style>
