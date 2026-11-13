<script setup lang="ts">
// The authorship block (spec 08, section 0). Every block of content was written
// by the source, the panel or you; each has one ink. Source text is set in the
// source face; panel and human text stay in the interface face.
import { computed } from 'vue'

export type OwnBy = 'source' | 'panel' | 'you'

const props = withDefaults(
  defineProps<{
    by: OwnBy
    /** Header text, e.g. "Panel draft" or "Yours · edited". Defaults per owner. */
    label?: string
    /** Mono detail after the label: a span id, a model, a time. */
    meta?: string
    /** Inline run of text: a source quote in curly quotes, or a short marked phrase. */
    inline?: boolean
    /** Source content described by a machine (a figure or equation description). */
    described?: boolean
    /** Hide the header even when label or meta is set. */
    bare?: boolean
  }>(),
  { label: undefined, meta: undefined },
)

const defaults: Record<OwnBy, string> = { source: 'Source', panel: 'Panel draft', you: 'Yours' }
const heading = computed(() => props.label ?? defaults[props.by])
const showHead = computed(() => !props.bare && (props.label !== undefined || props.meta !== undefined))
</script>

<template>
  <q v-if="inline && by === 'source'" class="pn-own-inline is-source"><slot /></q>
  <span v-else-if="inline" :class="['pn-own-inline', `is-${by}`]" :title="heading">
    <span class="tick" aria-hidden="true" /><span class="pn-sr-only">{{ heading }}: </span><slot />
  </span>
  <div v-else :class="['pn-own', `pn-own--${by}`, { described }]">
    <div v-if="showHead" class="head">
      <span class="who">{{ heading }}</span>
      <span v-if="meta" class="meta">{{ meta }}</span>
      <span v-if="$slots.actions" class="acts"><slot name="actions" /></span>
    </div>
    <span v-else class="pn-sr-only">{{ heading }}</span>
    <div class="body"><slot /></div>
  </div>
</template>

<style scoped>
.pn-own {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  min-width: 0;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: var(--pn-space-2);
  font-size: var(--pn-label-size);
  line-height: 1.4;
}

.acts {
  display: inline-flex;
  align-items: center;
  align-self: center;
  gap: 2px;
  margin-left: auto;
}

.who {
  font-weight: 550;
  font-stretch: 92%;
  letter-spacing: 0.012em;
  color: var(--pn-text-muted);
}

/* The human's voice is named in ink and carries the most weight; the panel's
   draft is named in pencil. */
.pn-own--you > .head .who {
  color: var(--pn-ink);
  font-weight: 650;
}

.pn-own--panel > .head .who {
  color: var(--pn-text-faint);
}

/* Meta is mostly words ("not yours yet", "edited"), so it reads in the UI face. */
.meta {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--pn-text-faint);
}

.pn-own--source .body {
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-source);
  line-height: var(--pn-source-lead);
  max-width: var(--pn-source-measure);
}

.pn-own--source.described .body {
  font-style: italic;
}

/* Machine-described source content: double hairline with a hatched cap. */
.pn-own--source.described::after {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  width: 4px;
  height: var(--pn-space-4);
  background: var(--pn-hatch);
}

.pn-own-inline.is-source {
  font-family: var(--pn-font-source);
  font-style: italic;
  quotes: '\201C' '\201D';
}

.pn-own-inline .tick {
  display: inline-block;
  width: var(--pn-rule-own);
  height: 0.9em;
  margin-right: var(--pn-space-1);
  vertical-align: -0.1em;
}

.is-panel .tick {
  background: var(--pn-hatch-fine);
}

.is-you .tick {
  background: var(--pn-own-you);
}
</style>
