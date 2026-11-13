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
  gap: var(--pn-space-1);
  min-height: 22px;
  padding: 1px 7px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius-sm);
  font-size: var(--pn-text-xs);
  font-weight: 500;
  line-height: 1.2;
  color: var(--pn-text-muted);
  white-space: nowrap;
}

.mono {
  font-family: var(--pn-font-mono);
  letter-spacing: 0;
  font-size: var(--pn-text-xs);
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
.solid.tone-strong {
  background: var(--pn-text);
}

/* In dark a filled tone glows; there a solid badge is the tone's soft ground in the tone's ink. */
.solid.tone-neutral {
  background: light-dark(var(--pn-text-muted), var(--pn-surface-muted));
  color: light-dark(var(--pn-on-strong), var(--pn-text));
}
.solid.tone-link {
  background: light-dark(var(--pn-accent), var(--pn-accent-soft));
  color: light-dark(var(--pn-on-strong), var(--pn-accent));
}
.solid.tone-ok {
  background: light-dark(var(--pn-ok), var(--pn-ok-soft));
  color: light-dark(var(--pn-on-strong), var(--pn-ok));
}
.solid.tone-warn {
  background: light-dark(var(--pn-warn), var(--pn-warn-soft));
  color: light-dark(var(--pn-on-strong), var(--pn-warn));
}
.solid.tone-bad {
  background: light-dark(var(--pn-danger), var(--pn-danger-soft));
  color: light-dark(var(--pn-on-strong), var(--pn-danger));
}
.solid.tone-signal {
  background: light-dark(var(--pn-signal), var(--pn-signal-soft));
  color: light-dark(var(--pn-on-strong), var(--pn-signal));
}
</style>
