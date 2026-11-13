<script setup lang="ts">
// Accessible modal dialog on reka-ui + motion-v. `bare` drops the visible
// header and the body padding and sits the card near the top of the window,
// for a surface that is all its own content (the command palette).
import { animateMini, useReducedMotion } from 'motion-v'
import {
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogOverlay,
  DialogPortal,
  DialogRoot,
  DialogTitle,
} from 'reka-ui'
import { nextTick, ref, watch } from 'vue'
import PButton from './PButton.vue'

withDefaults(
  defineProps<{
    title: string
    description?: string
    width?: string
    dismissible?: boolean
    /** Verb label of the primary action; emits `confirm`. */
    primary?: string
    primaryDisabled?: boolean
    busy?: boolean
    danger?: boolean
    bare?: boolean
  }>(),
  { description: undefined, width: '520px', dismissible: true, primary: undefined },
)
defineEmits<{ confirm: [] }>()
const open = defineModel<boolean>('open', { required: true })
const reduced = useReducedMotion()
const cardEl = ref<HTMLElement | null>(null)

watch(open, async (isOpen) => {
  if (!isOpen || reduced.value) return
  await nextTick()
  if (cardEl.value && typeof cardEl.value.animate === 'function') {
    animateMini(
      cardEl.value,
      { opacity: [0, 1], transform: ['translateY(6px)', 'translateY(0px)'] },
      { duration: 0.18, ease: [0.2, 0, 0, 1] },
    )
  }
})
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="pn-dialog-backdrop" />
      <DialogContent
        :class="['pn-dialog-wrap', { bare }]"
        aria-modal="true"
        :style="{ '--pn-dialog-width': width }"
        @escape-key-down="!dismissible && $event.preventDefault()"
        @pointer-down-outside="!dismissible && $event.preventDefault()"
        @interact-outside="!dismissible && $event.preventDefault()"
      >
        <div ref="cardEl" class="pn-dialog">
          <header :class="bare ? 'pn-sr-only' : 'head'">
            <DialogTitle class="title">{{ title }}</DialogTitle>
            <DialogClose v-if="dismissible" as-child>
              <PButton variant="ghost" size="sm" icon="close" label="Close" />
            </DialogClose>
          </header>
          <DialogDescription :class="description ? 'desc pn-muted' : 'pn-sr-only'">
            {{ description || title }}
          </DialogDescription>
          <div class="body"><slot /></div>
          <footer v-if="$slots.footer" class="foot"><slot name="footer" /></footer>
          <footer v-else-if="primary" class="foot">
            <PButton variant="ghost" :disabled="busy" @click="open = false">Cancel</PButton>
            <PButton
              :variant="danger ? 'danger' : 'primary'"
              :disabled="primaryDisabled"
              :loading="busy"
              @click="$emit('confirm')"
            >{{ primary }}</PButton>
          </footer>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<style scoped>
.pn-dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 80;
  background: var(--pn-veil);
}

.pn-dialog-wrap {
  position: fixed;
  z-index: 81;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  width: min(var(--pn-dialog-width, 520px), calc(100vw - 24px));
  max-height: calc(100vh - 48px);
  display: flex;
  flex-direction: column;
  outline: none;
}

.pn-dialog {
  display: flex;
  flex-direction: column;
  max-height: calc(100vh - 48px);
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  overflow: hidden;
  border: 0;
  border-radius: 12px;
  box-shadow: var(--pn-elevation-raised);
}

.bare {
  top: 14vh;
  transform: translateX(-50%);
}

.bare .body {
  padding: 0;
}

.head {
  flex: none;
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  padding: var(--pn-space-5) var(--pn-space-5) 0;
}

.title {
  flex: 1;
  font-size: var(--pn-text-lg);
  letter-spacing: -0.016em;
}

.desc {
  padding: var(--pn-space-1) var(--pn-space-5) 0;
  font-size: var(--pn-text-sm);
}

.body {
  flex: 1 1 auto;
  min-height: 0;
  padding: var(--pn-space-4) var(--pn-space-5) var(--pn-space-5);
  overflow: auto;
}

.foot {
  flex: none;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-5);
  border-top: 1px solid var(--pn-border);
  border-radius: 0 0 12px 12px;
  background: var(--pn-surface-muted);
}
</style>
