<script setup lang="ts">
// Compliance of one submission against its program: one row per check, its
// findings quoted from the source, each opening the source at its span. A
// finding without a span is a named absence (something the check looked for
// and did not find); its note says what. The checks are machine work, so they
// sit in pencil, signed; what they flag is the reader's to weigh.
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import PCite from '../../../kernel/record/PCite.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import { provideSourceNoun } from '../../../kernel/record/verify'
import POwn from '../../../kernel/ui/POwn.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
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
// A rule the program does not set is not a miss, so it is counted apart.
const skipped = computed(() => props.result.checks.filter((c) => c.status === 'not_applicable').length)
const sum = computed(() => {
  const asked = props.result.checks.length - skipped.value
  const parts = [asked ? `${passed.value} of ${asked} ${asked === 1 ? 'check' : 'checks'} passed` : 'No check applies']
  if (failed.value) parts.push(`${failed.value} failed`)
  if (skipped.value) parts.push(`${skipped.value} not set by this program`)
  return parts.join(' · ')
})
const weigh = computed(() => props.result.checks.filter((c) => c.status === 'fail' || c.status === 'warn').length)
const read = computed(() => `rules v${props.result.version} · ${props.result.pages === null ? 'no page count' : `${props.result.pages} pages`} · ${props.result.words.toLocaleString()} words read`)
</script>

<template>
  <div class="compliance">
    <p class="head">
      <span class="sum">{{ sum }}</span>
      <PProvenance who="Compliance check" :cost="read" />
    </p>
    <p v-if="weigh" class="weigh">
      <span class="pn-sign pn-sign--ink" aria-hidden="true" />
      <span>{{ weigh === 1 ? 'One check is' : `${weigh} checks are` }} yours to weigh. A check matches patterns and can be wrong either way; open a finding to read it on the page.</span>
    </p>
    <div class="checks pn-pencil">
      <section v-for="c in result.checks" :key="c.check" :class="['check', `is-${c.status}`]">
        <div class="row">
          <h3>{{ checkLabel(c.check) }}</h3>
          <PBadge :tone="STATUS[c.status]?.tone ?? 'neutral'">{{ STATUS[c.status]?.label ?? c.status }}</PBadge>
        </div>
        <div class="body">
          <p class="detail">{{ c.detail }}</p>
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

.weigh {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

/* The machine's checks: tracing paper with a hatched edge. */
.checks {
  padding: 0;
}

/* One card for the checks: a row a check, its name and verdict beside what it found. */
.check {
  display: grid;
  grid-template-columns: 190px minmax(0, 1fr);
  gap: 6px var(--pn-space-4);
  padding: 14px var(--pn-space-4) 14px calc(var(--pn-edge) + var(--pn-space-4));
}

.check + .check {
  border-top: 1px solid var(--pn-pencil-line);
}

.row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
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
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.detail::first-letter {
  text-transform: uppercase;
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
