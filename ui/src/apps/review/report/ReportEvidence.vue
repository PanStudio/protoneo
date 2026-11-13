<script setup lang="ts">
// The panel's weaknesses and strengths as comments on passages: each is a
// seat's pencil note that names who raised it, links its ledger event, and
// opens its quote in the source.
import { computed, ref } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import PCite from '../../../kernel/record/PCite.vue'
import EventRef from '../../../kernel/record/EventRef.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import PTabs from '../../../kernel/ui/PTabs.vue'
import type { EvidenceItem } from './model'

const props = defineProps<{ weaknesses: readonly EvidenceItem[]; strengths: readonly EvidenceItem[]; activeSpan: string | null }>()
const record = useRecord()
const tab = ref(props.weaknesses.length ? 'weak' : 'strong')
const items = computed(() => (tab.value === 'weak' ? props.weaknesses : props.strengths))
</script>

<template>
  <section v-if="weaknesses.length || strengths.length" id="rep-comments" class="ev" aria-labelledby="ev-h">
    <header class="head">
      <h2 id="ev-h">Comments on passages</h2>
      <PTabs
        v-model="tab"
        label="Comments on passages"
        :tabs="[
          { id: 'weak', label: 'Weaknesses', count: weaknesses.length },
          { id: 'strong', label: 'Strengths', count: strengths.length },
        ]"
      />
    </header>
    <ol class="list">
      <li v-for="(it, i) in items" :key="it.eventId ?? i" class="item">
        <div class="meta">
          <PProvenance :who="it.speaker ? (record?.roster.short(it.speaker) ?? it.speaker) : 'The panel'" />
          <span v-if="it.criterionId" class="crit">{{ it.criterionId.replace(/_/g, ' ') }}</span>
          <EventRef v-if="it.eventId" :ids="[it.eventId]" :label="it.eventId" />
          <VerifyMark class="vm" :status="it.verification" />
        </div>
        <p class="text">{{ it.text }}</p>
        <div v-for="(c, k) in it.citations.filter((x) => x.spanId)" :key="k" :class="['q', { active: activeSpan === c.spanId }]">
          <PCite :quote="c.quote" :status="c.status" :citation="c" :lines="3" />
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.ev {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  scroll-margin-top: var(--pn-space-4);
}

.head {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

h2 {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-xl);
  font-weight: 500;
  letter-spacing: -0.01em;
  line-height: 1.2;
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
}

/* Each comment is a seat's: a fine hatched rule in the margin, the words in the reading face. */
.item {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 0 14px calc(var(--pn-edge) + var(--pn-space-3));
  border-bottom: 1px solid var(--pn-border);
}

.item::before {
  content: '';
  position: absolute;
  inset: 16px auto 16px 0;
  width: 3px;
  border-radius: 2px;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.meta {
  display: flex;
  align-items: center;
  gap: 6px 10px;
  font-size: var(--pn-text-sm);
  flex-wrap: wrap;
}

.crit {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.vm {
  margin-left: auto;
}

.text {
  max-width: 68ch;
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-read);
  line-height: 1.5;
}

.q {
  margin-inline: -8px;
  padding: 4px 8px;
  border-radius: var(--pn-radius);
}

.q.active {
  background: var(--pn-hl-on);
}
</style>
