<script setup lang="ts">
export type BadgeTone = 'neutral' | 'link' | 'ok' | 'warn' | 'bad' | 'signal' | 'strong'

withDefaults(defineProps<{ tone?: BadgeTone; solid?: boolean; mono?: boolean }>(), {
  tone: 'neutral',
})
</script>

<template>
  <span :class="['pn-badge', `tone-${tone}`, { solid, mono }]"><slot /></span>
</template>

<style scoped>
.pn-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 26px;
  padding: 3px 8px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-pill);
  font-size: var(--pn-text-xs);
  font-weight: 500;
  line-height: 1;
  color: var(--pn-text-muted);
  white-space: nowrap;
}

.mono {
  font-family: var(--pn-font-mono);
  letter-spacing: 0.04em;
  text-transform: uppercase;
  font-size: var(--pn-label-size);
}

.tone-link {
  color: var(--pn-accent);
  border-color: currentColor;
}
.tone-ok {
  color: var(--pn-ok);
  border-color: currentColor;
}
.tone-warn {
  color: var(--pn-warn);
  border-color: currentColor;
}
.tone-bad {
  color: var(--pn-danger);
  border-color: currentColor;
}
.tone-signal {
  color: var(--pn-signal);
  border-color: currentColor;
}
.tone-strong {
  color: var(--pn-text);
  border-color: var(--pn-text);
}

.solid {
  border-color: transparent;
  color: var(--pn-on-strong);
}
.solid.tone-neutral {
  background: var(--pn-text-muted);
}
.solid.tone-link {
  background: var(--pn-accent);
}
.solid.tone-ok {
  background: var(--pn-ok);
}
.solid.tone-warn {
  background: var(--pn-warn);
}
.solid.tone-bad {
  background: var(--pn-danger);
}
.solid.tone-signal {
  background: var(--pn-signal);
}
.solid.tone-strong {
  background: var(--pn-text);
}
</style>
