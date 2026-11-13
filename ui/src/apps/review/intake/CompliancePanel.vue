<script setup lang="ts">
// Compliance of one submission against its program: one row per check, its
// findings quoted from the source, each opening the source at its span. A
// finding without a span is a named absence (something the check looked for
// and did not find); its note says what.
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import PCite from '../../../kernel/record/PCite.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import { provideSourceNoun } from '../../../kernel/record/verify'
import POwn from '../../../kernel/ui/POwn.vue'
import PBadge, { type BadgeTone } from '../../../kernel/ui/PBadge.vue'
import { checkLabel, type ComplianceResult } from './submissions'

const props = defineProps<{ result: ComplianceResult; sources: { source_id: string; title: string }[] }>()
const router = useRouter()
provideSourceNoun('paper')

const STATUS: Record<string, { label: string; tone: BadgeTone }> = {
  pass: { label: 'Pass', tone: 'ok' },
  warn: { label: 'Check', tone: 'warn' },
  fail: { label: 'Fail', tone: 'bad' },
  not_applicable: { label: 'Not checked', tone: 'neutral' },
}
const titles = computed(() => new Map(props.sources.map((s) => [s.source_id, s.title])))
const multi = computed(() => props.sources.length > 1)
const failed = computed(() => props.result.checks.filter((c) => c.status === 'fail').length)
// The locator already prints the page, so a note's own "page 9" is dropped.
function note(f: { note?: string | null; page?: number | null }): string {
  const text = f.note ?? ''
  return f.page == null ? text : text.replace(new RegExp(`,?\\s*(on )?page ${f.page}\\b`, 'i'), '').trim()
}
const passed = computed(() => props.result.checks.filter((c) => c.status === 'pass').length)
</script>

<template>
  <div class="compliance">
    <p class="head">
      <span class="sum">{{ passed }} of {{ result.checks.length }} checks passed<template v-if="failed"> · {{ failed }} failed</template></span>
      <span class="pn-faint">{{ result.pages === null ? 'No page count' : `${result.pages} pages` }} · {{ result.words.toLocaleString() }} words</span>
    </p>
    <div class="checks pn-card">
      <section v-for="c in result.checks" :key="c.check" :class="['check', `is-${c.status}`]">
        <div class="row">
          <h3>{{ checkLabel(c.check) }}</h3>
          <PBadge :tone="STATUS[c.status]?.tone ?? 'neutral'">{{ STATUS[c.status]?.label ?? c.status }}</PBadge>
          <p v-if="c.score != null" class="score" :title="`Likelihood ${c.score} of 100, ${c.confidence ?? 'unknown'} confidence`">
            <span class="meter" aria-hidden="true"><span :style="{ width: `${c.score}%` }" /></span>
            <span class="num">{{ c.score }}<span class="pn-faint">/100</span></span>
            <span v-if="c.confidence" class="pn-faint">{{ c.confidence }} confidence</span>
          </p>
        </div>
        <div class="body">
          <p class="detail">{{ c.detail }}</p>
          <details v-if="c.ai" class="ai">
            <summary>
              <span>What the estimate rests on</span>
              <span class="pn-faint">patterns model-typical in {{ c.ai.recurring_in }} of {{ c.ai.sections }} sections<template v-if="c.ai.vendors.length"> · authors name {{ c.ai.vendors.join(', ') }}</template></span>
            </summary>
            <ul class="signals">
              <li v-for="s in c.ai.signals" :key="s.name" class="signal">
                <span class="label">{{ s.label }}</span>
                <span class="meter" aria-hidden="true"><span :style="{ width: `${Math.round(s.strength * 100)}%` }" /></span>
                <span class="val pn-faint">{{ s.unit === 'per 1k words' ? `${s.value} / 1k words` : s.value }}</span>
                <span v-if="s.examples.length" class="ex pn-faint">{{ s.examples.join(' · ') }}</span>
              </li>
            </ul>
            <p class="pn-faint legend">Each bar runs from typical human academic prose (empty) to typical model prose (full). The estimate informs the review and never changes a score.</p>
          </details>
          <ul v-if="c.findings.length || c.omitted" class="findings">
            <li v-for="(f, i) in c.findings" :key="i" class="finding">
              <template v-if="f.span_id && f.source_id">
                <PCite :quote="f.quote" :page="f.page" :span="f.page == null ? f.span_id : null" @open="router.push({ path: `/sources/${f.source_id}`, query: { span: f.span_id } })">
                  <template v-if="note(f) || multi" #note>
                    {{ note(f) }}<template v-if="multi">{{ note(f) ? ' · ' : '' }}{{ titles.get(f.source_id) ?? f.source_id }}</template>
                  </template>
                </PCite>
              </template>
              <template v-else>
                <span class="absent"><PBadge tone="warn">Not found</PBadge>{{ f.note }}</span>
                <template v-if="f.quote"><VerifyMark status="uncited" /><POwn by="source" inline>{{ f.quote }}</POwn></template>
              </template>
            </li>
            <li v-if="c.omitted" class="more">{{ c.omitted }} more {{ c.omitted === 1 ? 'finding' : 'findings' }} not listed</li>
          </ul>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.compliance {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
  font-size: var(--pn-text-sm);
}

.sum {
  font-weight: 550;
}

/* One card for the checks: a row a check, its name and verdict beside what it found. */
.check {
  display: grid;
  grid-template-columns: 190px minmax(0, 1fr);
  gap: 6px var(--pn-space-4);
  padding: 14px var(--pn-space-4);
}

.check + .check {
  border-top: 1px solid var(--pn-border);
}

.row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
}

.score {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  font-size: var(--pn-text-xs);
}

.meter {
  width: 64px;
  height: 4px;
  border-radius: 2px;
  background: var(--pn-border);
  overflow: hidden;
}

.meter > span {
  display: block;
  height: 100%;
  background: var(--pn-text-faint);
}

.is-warn .meter > span {
  background: var(--pn-warn);
}

.num {
  font-variant-numeric: tabular-nums;
  font-weight: 550;
}

h3 {
  font-size: var(--pn-text-sm);
  font-weight: 550;
}

.body {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.detail {
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.detail::first-letter {
  text-transform: uppercase;
}

.ai {
  font-size: var(--pn-text-xs);
}

.ai summary {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 10px;
  cursor: pointer;
  font-weight: 550;
}

.ai summary .pn-faint {
  font-weight: 400;
}

.signals {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
  display: grid;
  grid-template-columns: minmax(0, max-content) 64px max-content;
  gap: 6px 10px;
  align-items: center;
}

.signal {
  display: contents;
}

.signal .ex {
  grid-column: 1 / -1;
  margin: -4px 0 2px;
}

.val {
  font-variant-numeric: tabular-nums;
}

.legend {
  margin-top: 8px;
  line-height: 1.5;
}

.findings {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.finding {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.finding :deep(.loc) {
  white-space: normal;
  overflow-wrap: anywhere;
}

.more {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.absent {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-sm);
}

@media (max-width: 760px) {
  .check {
    grid-template-columns: minmax(0, 1fr);
  }

  .row {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
  }
}
</style>
