<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import PIcon from './PIcon.vue'

const props = withDefaults(
  defineProps<{
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
    size?: 'sm' | 'md' | 'lg'
    icon?: string
    iconRight?: string
    to?: RouteLocationRaw
    href?: string
    type?: 'button' | 'submit'
    loading?: boolean
    disabled?: boolean
    /** Accessible name when the button shows only an icon. */
    label?: string
  }>(),
  { variant: 'secondary', size: 'md', type: 'button' },
)

const tag = computed(() => (props.to ? RouterLink : props.href ? 'a' : 'button'))
const attrs = computed(() => {
  if (props.to) return { to: props.to }
  if (props.href) return { href: props.href }
  return { type: props.type, disabled: props.disabled || props.loading }
})
const iconSize = computed(() => (props.size === 'sm' ? 14 : 16))
</script>

<template>
  <component
    :is="tag"
    v-bind="attrs"
    :class="['pn-btn', `pn-btn--${variant}`, `pn-btn--${size}`, { 'is-loading': loading }]"
    :aria-label="label"
    :aria-busy="loading || undefined"
  >
    <span v-if="loading" class="spinner" aria-hidden="true" />
    <PIcon v-else-if="icon" :name="icon" :size="iconSize" />
    <slot />
    <PIcon v-if="iconRight" :name="iconRight" :size="iconSize - 2" />
  </component>
</template>

<style scoped>
.pn-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--pn-space-2);
  height: var(--pn-control-height);
  padding: 0 var(--pn-space-4);
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-control);
  color: var(--pn-text);
  font: 500 var(--pn-text-sm) / 1 var(--pn-font);
  white-space: nowrap;
  cursor: pointer;
  text-decoration: none;
  transition:
    background var(--pn-dur-1) var(--pn-ease),
    border-color var(--pn-dur-1) var(--pn-ease),
    color var(--pn-dur-1) var(--pn-ease),
    transform var(--pn-dur-1) var(--pn-ease);
}

.pn-btn:focus-visible {
  outline-offset: 2px;
}

.pn-btn:hover:not(:disabled) {
  border-color: var(--pn-border-strong);
  background: var(--pn-surface-muted);
  text-decoration: none;
}

.pn-btn:active:not(:disabled) {
  box-shadow: none;
  transform: translateY(1px);
}

.pn-btn.is-loading {
  cursor: progress;
}

/* Disabled stays legible: say why next to the control, not by fading it out. */
.pn-btn:disabled {
  border-color: var(--pn-border);
  box-shadow: none;
  background: var(--pn-surface-muted);
  color: var(--pn-text-faint);
  cursor: not-allowed;
}

/* The one ink-filled button on a surface: your commitment, in your ink. */
.pn-btn--primary {
  background: var(--pn-ink);
  border-color: var(--pn-ink);
  box-shadow:
    inset 0 1px 0 color-mix(in oklch, var(--pn-on-ink) 14%, transparent),
    var(--pn-shadow-control);
  color: var(--pn-on-ink);
  font-weight: 550;
}

.pn-btn--primary:hover:not(:disabled) {
  background: var(--pn-ink-deep);
  border-color: var(--pn-ink-deep);
}

/* Pressed: the ink goes down into the stock. It snaps in under the finger and
   eases back out on release. */
.pn-btn--primary:active:not(:disabled) {
  background: var(--pn-ink-press);
  border-color: var(--pn-ink-press);
  box-shadow: inset 0 2px 3px -1px oklch(0.12 0.06 295 / 0.5);
  transition-duration: 0ms;
}

.pn-btn--primary:disabled {
  border-color: var(--pn-border);
  background: var(--pn-surface-muted);
  color: var(--pn-text-faint);
}

.pn-btn--ghost {
  border-color: transparent;
  box-shadow: none;
  background: transparent;
  color: var(--pn-text-muted);
}

.pn-btn--ghost:hover:not(:disabled) {
  border-color: transparent;
  background: var(--pn-surface-muted);
  color: var(--pn-text);
}

.pn-btn--ghost:disabled {
  border-color: transparent;
  background: transparent;
}

.pn-btn--danger {
  border-color: var(--pn-danger);
  color: var(--pn-danger);
}

.pn-btn--danger:hover:not(:disabled) {
  border-color: var(--pn-danger);
  background: var(--pn-danger-soft);
}

.pn-btn--sm {
  height: var(--pn-control-height-sm);
  padding: 0 var(--pn-space-3);
  font-size: var(--pn-text-sm);
}

.pn-btn--lg {
  height: var(--pn-control-height-lg);
  padding: 0 var(--pn-space-5);
  font-size: var(--pn-text-md);
}

.spinner {
  width: 12px;
  height: 12px;
  border: 1.5px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
  animation: spin 700ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
