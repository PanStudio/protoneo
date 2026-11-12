<script setup lang="ts">
// The source lookups a retrieval-mode turn made: each call's request and a
// compact view of what came back, with every span marker opening its span.
import { computed } from 'vue'
import { useRecord } from '../record/context'
import { toolCalls } from './transcript'

const props = defineProps<{ transcript: unknown }>()
const record = useRecord()
const calls = computed(() => toolCalls(props.transcript))
const SHOWN = 6

function clip(text: string, n = 160): string {
  return text.length > n ? `${text.slice(0, n - 1)}…` : text
}

function open(spanId: string): void {
  record?.openCitation({ spanId, eventId: null, quote: '', status: 'not_checked' })
}
</script>

<template>
  <section v-if="calls.length" class="tools" aria-label="Source lookups">
    <h3>Source lookups <span class="pn-faint">{{ calls.length }}</span></h3>
    <p class="pn-faint lead">Tool calls the model made during this turn. In retrieval mode it sees only the outline and reads spans this way.</p>
    <ol>
      <li v-for="(c, i) in calls" :key="i" :class="{ failed: c.failed }">
        <div class="req">
          <span class="name">{{ c.name }}</span>
          <span class="arg">{{ c.request }}</span>
          <span v-if="c.attempt > 1" class="pn-faint">attempt {{ c.attempt }}</span>
        </div>
        <p v-if="c.failed" class="pn-error res">{{ c.headline || 'The call failed.' }}</p>
        <template v-else>
          <p v-if="c.headline" class="pn-faint res">{{ c.headline }}</p>
          <ul v-if="c.lines.length" class="hits">
            <li v-for="l in c.lines.slice(0, SHOWN)" :key="l.marker">
              <button v-if="l.spanId && record" type="button" class="span-ref" :title="`Open ${l.marker} in the source`" @click="open(l.spanId)">{{ l.marker }}</button>
              <span v-else class="pn-mono">{{ l.marker }}</span>
              <span class="txt">{{ clip(l.text) }}</span>
            </li>
            <li v-if="c.lines.length > SHOWN" class="pn-faint">and {{ c.lines.length - SHOWN }} more spans</li>
          </ul>
          <p v-else-if="!c.headline" class="pn-faint res">No spans returned.</p>
        </template>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.tools {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

h3 {
  font-size: 13px;
}

.lead {
  font-size: var(--pn-text-xs);
  margin: 0;
}

ol {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

ol > li {
  padding: 8px 10px 8px calc(var(--pn-rule-own) + 10px);
  background: var(--pn-surface-muted);
}

ol > li:not(.failed) {
  position: relative;
}

ol > li:not(.failed)::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: var(--pn-rule-own);
  background: var(--pn-hatch);
}

ol > li.failed {
  border-left: var(--pn-rule-own) solid var(--pn-danger);
}

.req {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: baseline;
  font-size: 13px;
}

.name {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  font-weight: 600;
}

.arg {
  overflow-wrap: anywhere;
}

.res {
  margin: 4px 0 0;
  font-size: var(--pn-text-xs);
}

.hits {
  margin: 6px 0 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 3px;
  font-size: 13px;
}

.hits li {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.span-ref {
  flex: none;
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-accent);
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}

.txt {
  min-width: 0;
  overflow-wrap: anywhere;
  color: var(--pn-text-muted);
}
</style>
