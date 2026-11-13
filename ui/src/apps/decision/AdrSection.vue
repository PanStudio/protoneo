<script setup lang="ts">
// One section of the decision record: the writer's draft as an exchange in
// pencil, grounded in the quotes it cites, followed by what the ledger holds
// for it (the assessors' costs and risks, or the cruxes left open).
import EventCard from '../../kernel/record/EventCard.vue'
import PCite from '../../kernel/record/PCite.vue'
import RecordProse from '../../kernel/record/RecordProse.vue'
import type { ReportSection } from '../../kernel/report/adapters'
import type { LedgerCitation, LedgerEntry } from '../../kernel/run/adapters'
import type { Roster } from '../../kernel/run/display'
import PExchange from '../../kernel/ui/PExchange.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'

export interface Crux {
  title: string
  camps: { value: string | boolean; who: string[] }[]
}

defineProps<{
  sec: ReportSection
  when: string | null
  ledger: readonly string[]
  cruxes: readonly Crux[]
  roster: Roster
  event: (id: string) => LedgerEntry | null
}>()
const emit = defineEmits<{ citation: [citation: LedgerCitation] }>()

const span = (c: LedgerCitation): string | null => (c.spanId ? `s:${c.spanId.split(':').pop()}` : null)
</script>

<template>
  <section class="sec" :aria-labelledby="`adr-${sec.sectionId}`">
    <h2 :id="`adr-${sec.sectionId}`">{{ sec.title }}</h2>
    <PExchange
      kind="Draft" who="The writer" :when="when" :lines="sec.bodyMd.length > 900 ? 12 : 0" :state="sec.error ? 'error' : 'idle'" :error="sec.error"
      :statuses="sec.citations.map((c) => c.status)"
    >
      <RecordProse :text="sec.bodyMd" />
      <template v-if="sec.citations.length" #quotes>
        <ul class="quotes">
          <li v-for="(c, i) in sec.citations" :key="i">
            <PCite :quote="c.quote" :status="c.status" :span="span(c)" :citation="c" @open="emit('citation', c)" />
          </li>
        </ul>
      </template>
    </PExchange>

    <div v-if="ledger.length" class="ledger">
      <h3>On the record, as the assessors put it</h3>
      <template v-for="id in ledger" :key="id">
        <EventCard v-if="event(id)" :entry="event(id)!" compact />
      </template>
    </div>

    <div v-if="cruxes.length" class="ledger">
      <h3 id="adr-cruxes">Where the panel still disagrees</h3>
      <ul class="cruxes" aria-labelledby="adr-cruxes">
        <li v-for="(c, i) in cruxes" :key="i" class="crux">
          <h3><span class="diamond" aria-hidden="true" />{{ c.title }}</h3>
          <div class="camps">
            <div v-for="(camp, k) in c.camps" :key="k" class="camp">
              <PScoreCell :value="camp.value" size="sm" />
              <span v-for="pid in camp.who" :key="pid" class="pn-who" :style="{ '--who': roster.color(pid) }">{{ roster.short(pid) }}</span>
            </div>
          </div>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.sec {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  scroll-margin-top: calc(var(--pn-above, 0px) + var(--pn-space-5));
}

.sec > h2 {
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
  font-size: var(--pn-text-lg);
}

.quotes {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-xs);
}

.ledger {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding-left: var(--pn-space-4);
  border-left: 1px solid var(--pn-border);
}

.ledger > h3 {
  font-size: var(--pn-label-size);
  font-weight: 600;
  color: var(--pn-text-faint);
}

.cruxes {
  margin: 0;
  padding: 0;
  list-style: none;
}

/* A crux is a disagreement the panel left open: the signal edge marks it; the seats keep their colours. */
.crux {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: var(--pn-space-3) 0 var(--pn-space-3) var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
  box-shadow: inset 2px 0 0 var(--pn-signal);
}

.crux h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-md);
  font-weight: 550;
}

.diamond {
  flex: none;
  width: 8px;
  height: 8px;
  rotate: 45deg;
  background: var(--pn-signal);
}

.camps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
}

.camp {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  font-size: var(--pn-text-sm);
}
</style>
