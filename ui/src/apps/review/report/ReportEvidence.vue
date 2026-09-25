<script setup lang="ts">
// The panel's weaknesses and strengths as anchored comments: each names who
// raised it, links its ledger event, and opens its quote in the source.
import { computed, ref } from 'vue'
import { useRecord } from '../../../kernel/record/context'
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
        <span v-if="it.speaker" class="who" :style="{ color: record?.roster.color(it.speaker) }">
          <span class="dot" :style="{ background: record?.roster.color(it.speaker) }" />{{ record?.roster.short(it.speaker) ?? it.speaker }}
        </span>
        <span v-if="it.criterionId" class="pn-faint">{{ it.criterionId.replace(/_/g, ' ') }}</span>
        <EventRef v-if="it.eventId" :ids="[it.eventId]" :label="it.eventId" />
        <VerifyMark class="vm" :status="it.verification" />
      </div>
      <p class="text">{{ it.text }}</p>
      <button
        v-for="(c, k) in it.citations.filter((x) => x.spanId)"
        :key="k"
        type="button"
        :class="['q', { active: activeSpan === c.spanId }]"
        :data-connect="activeSpan === c.spanId ? 'from' : undefined"
        @click="record?.openCitation(c, $event.currentTarget as HTMLElement)"
      >
        “{{ c.quote }}”
      </button>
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
  padding: 12px 0;
  border-bottom: 1px solid var(--pn-border);
}

.meta {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-sm);
  flex-wrap: wrap;
}

.who {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.vm {
  margin-left: auto;
}

.text {
  font-size: var(--pn-text-md);
  line-height: 1.5;
}

.q {
  align-self: flex-start;
  border: 0;
  border-left: 2px solid var(--pn-border);
  padding: 1px 0 1px 10px;
  background: none;
  color: var(--pn-text-muted);
  font: italic 400 var(--pn-read-size)/1.5 var(--pn-font-read);
  text-align: left;
  cursor: pointer;
}

.q:hover {
  border-left-color: var(--pn-accent);
  color: var(--pn-text);
}

.q.active {
  border-left-color: var(--pn-accent);
  background: var(--pn-hl-on);
  color: var(--pn-text);
}
</style>
