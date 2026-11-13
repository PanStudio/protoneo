<script setup lang="ts">
// A step's header (spec 09, path): where on the route this is, whose step it is,
// what happens here and what you do, in that order. Pencil sign for the
// machines' steps, ink sign for yours.
withDefaults(
  defineProps<{
    title: string
    step?: number | null
    of?: number | null
    owner?: 'machine' | 'human'
    /** Short state words after the owner: "At work", "Done". */
    status?: string | null
  }>(),
  { step: null, of: null, owner: 'human', status: null },
)
</script>

<template>
  <header :class="['pn-stephead', owner]">
    <div class="say">
      <p class="eyebrow">
        <span :class="['pn-sign', owner === 'human' ? 'pn-sign--ink' : 'pn-sign--pencil']" aria-hidden="true" />
        <span v-if="step !== null">Step {{ step }}<template v-if="of"> of {{ of }}</template></span>
        <span class="owner">{{ owner === 'human' ? 'Yours' : 'The machines' }}</span>
        <span v-if="status" class="status">{{ status }}</span>
      </p>
      <h2 class="title">{{ title }}</h2>
      <p v-if="$slots.default" class="lede"><slot /></p>
    </div>
    <div v-if="$slots.actions" class="acts"><slot name="actions" /></div>
  </header>
</template>

<style scoped>
.pn-stephead {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--pn-space-3) var(--pn-space-6);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1 1 360px;
  min-width: 0;
}

.eyebrow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 600;
  color: var(--pn-text-faint);
}

.eyebrow > span + span:not(.pn-sign)::before {
  content: '·';
  margin-right: var(--pn-space-2);
}

.pn-sign + span::before {
  content: none !important;
}

.human .owner {
  color: var(--pn-ink);
}

.title {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-xl);
  font-weight: 600;
  line-height: 1.15;
  letter-spacing: -0.015em;
  text-wrap: balance;
}

.lede {
  font-size: var(--pn-text-read);
  line-height: 1.55;
  color: var(--pn-text-muted);
  max-width: var(--pn-measure);
  text-wrap: pretty;
}

.acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}
</style>
