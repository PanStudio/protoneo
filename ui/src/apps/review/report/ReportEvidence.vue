<script setup lang="ts">
// The panel's weaknesses and strengths as anchored comments: each names who
// raised it, links its ledger event, and opens its quote in the source.
import { computed, ref } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import PCite from '../../../kernel/record/PCite.vue'
import EventRef from '../../../kernel/record/EventRef.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import PTabs from '../../../kernel/ui/PTabs.vue'
import type { EvidenceItem } from './model'

const props = defineProps<{ weaknesses: readonly EvidenceItem[]; strengths: readonly EvidenceItem[]; activeSpan: string | null }>()
const record = useRecord()
const tab = ref(props.weaknesses.length ? 'weak' : 'strong')
const items = computed(() => (tab.value === 'weak' ? props.weaknesses : props.strengths))
</script>

<template>
  <section v-if="weaknesses.length || strengths.length" class="ev" aria-label="Anchored comments">
    <PTabs
      v-model="tab"
      label="Anchored comments"
      :tabs="[
        { id: 'weak', label: 'Weaknesses', count: weaknesses.length },
        { id: 'strong', label: 'Strengths', count: strengths.length },
      ]"
    />
    <article v-for="(it, i) in items" :key="it.eventId ?? i" class="item">
      <div class="meta">
        <span v-if="it.speaker" class="pn-who" :style="{ '--who': record?.roster.color(it.speaker) }">{{ record?.roster.short(it.speaker) ?? it.speaker }}</span>
        <span v-if="it.criterionId" class="pn-faint">{{ it.criterionId.replace(/_/g, ' ') }}</span>
        <EventRef v-if="it.eventId" :ids="[it.eventId]" :label="it.eventId" />
        <VerifyMark class="vm" :status="it.verification" />
      </div>
      <p class="text">{{ it.text }}</p>
      <div v-for="(c, k) in it.citations.filter((x) => x.spanId)" :key="k" :class="['q', { active: activeSpan === c.spanId }]">
        <PCite :quote="c.quote" :status="c.status" :citation="c" :lines="3" />
      </div>
    </article>
  </section>
</template>

<style scoped>
.ev {
  display: flex;
  flex-direction: column;
}

.item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 0;
  border-bottom: 1px solid var(--pn-border);
}

.meta {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-sm);
  flex-wrap: wrap;
}

.vm {
  margin-left: auto;
}

.text {
  max-width: 72ch;
  font-size: var(--pn-text-md);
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
