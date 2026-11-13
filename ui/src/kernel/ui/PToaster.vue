<script setup lang="ts">
// Bottom-right notices on a raised surface. The 4px left rule is the actor's
// ink (solid: you did it; hatched: a machine finished it). Errors persist and
// are announced as alerts.
import { useToastsStore, type Toast } from '../stores/toasts'
import PIcon from './PIcon.vue'

const toasts = useToastsStore()
const icons = { info: 'info', ok: 'check', bad: 'alert' } as const

function act(t: Toast): void {
  t.action?.run()
  toasts.dismiss(t.id)
}
</script>

<template>
  <div class="pn-toaster" aria-live="polite">
    <TransitionGroup name="toast">
      <div
        v-for="t in toasts.items"
        :key="t.id"
        :class="['toast', `tone-${t.tone}`, t.actor === 'machine' ? 'pn-own--panel' : 'pn-own--you']"
        :role="t.tone === 'bad' ? 'alert' : 'status'"
      >
        <PIcon :name="icons[t.tone]" :size="16" class="icon" />
        <span class="text">{{ t.text }}</span>
        <button v-if="t.action" type="button" class="act" @click="act(t)">{{ t.action.label }}</button>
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
  right: var(--pn-space-4);
  bottom: calc(var(--pn-space-4) + env(safe-area-inset-bottom, 0px));
  z-index: 100;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  width: min(420px, calc(100vw - 32px));
}

.toast {
  display: flex;
  align-items: flex-start;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-2) var(--pn-space-3) calc(var(--pn-rule-own) + var(--pn-space-3));
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-shadow-float);
  /* Clips the owner rule to the rounded corner. */
  overflow: hidden;
  font-size: var(--pn-text-sm);
}

.icon {
  flex: none;
  margin-top: 2px;
  color: var(--pn-text-muted);
}

.tone-ok .icon {
  color: var(--pn-ok);
}

.tone-bad .icon {
  color: var(--pn-danger);
}

.text {
  flex: 1;
  padding-top: 1px;
}

.act {
  flex: none;
  min-height: 28px;
  padding: 0 var(--pn-space-2);
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: 600 var(--pn-text-sm) var(--pn-font);
  cursor: pointer;
}

.x {
  flex: none;
  display: grid;
  place-items: center;
  min-width: 28px;
  min-height: 28px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  cursor: pointer;
}

.x:hover {
  color: var(--pn-text);
}

.toast-enter-active,
.toast-leave-active {
  transition:
    opacity var(--pn-dur-2) var(--pn-ease),
    transform var(--pn-dur-2) var(--pn-ease);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
</style>
