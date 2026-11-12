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
const passed = computed(() => props.result.checks.filter((c) => c.status === 'pass').length)
</script>

<template>
  <div class="compliance">
    <p class="head">
      <span>{{ passed }} of {{ result.checks.length }} checks passed<template v-if="failed"> · {{ failed }} failed</template></span>
      <span class="pn-faint">{{ result.pages === null ? 'No page count' : `${result.pages} pages` }} · {{ result.words.toLocaleString() }} words</span>
    </p>
    <section v-for="c in result.checks" :key="c.check" :class="['check', 'pn-own--panel', `is-${c.status}`]">
      <div class="row">
        <h3>{{ checkLabel(c.check) }}</h3>
        <PBadge :tone="STATUS[c.status]?.tone ?? 'neutral'" mono>{{ STATUS[c.status]?.label ?? c.status }}</PBadge>
        <p class="detail pn-prose pn-muted">{{ c.detail }}</p>
      </div>
      <ul v-if="c.findings.length || c.omitted" class="findings">
        <li v-for="(f, i) in c.findings" :key="i" class="finding">
          <template v-if="f.span_id && f.source_id">
            <PCite :quote="f.quote" status="not_checked" :page="f.page" :span="f.page == null ? f.span_id : null" @open="router.push({ path: `/sources/${f.source_id}`, query: { span: f.span_id } })" />
            <span class="meta pn-faint">
              {{ f.note }}<template v-if="f.page !== null && f.page !== undefined"> · page {{ f.page }}</template><template v-if="multi"> · {{ titles.get(f.source_id) ?? f.source_id }}</template>
            </span>
          </template>
          <template v-else>
            <span class="absent"><PBadge tone="warn" mono>Not found</PBadge>{{ f.note }}</span>
            <template v-if="f.quote"><VerifyMark status="uncited" /><POwn by="source" inline>{{ f.quote }}</POwn></template>
          </template>
        </li>
        <li v-if="c.omitted" class="more pn-faint">{{ c.omitted }} more {{ c.omitted === 1 ? 'finding' : 'findings' }} not listed</li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.compliance {
  display: flex;
  flex-direction: column;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding-bottom: 10px;
  font-size: var(--pn-text-sm);
}

.check {
  padding: 12px 0 12px 14px;
  border-top: 1px solid var(--pn-border);
}

.row {
  display: grid;
  grid-template-columns: 160px auto minmax(0, 1fr);
  gap: 6px 14px;
  align-items: baseline;
}

h3 {
  font-size: var(--pn-text-md);
}

.detail {
  font-size: var(--pn-text-read);
}

.findings {
  list-style: none;
  margin: 8px 0 0;
  padding: 0 0 0 174px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.finding {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.finding :deep(.quote) { font-size: var(--pn-text-source); }
.finding :deep(.chip) { max-width: 100%; flex-wrap: wrap; }
.finding :deep(.loc) { white-space: normal; overflow-wrap: anywhere; }

.meta,
.more {
  font-size: var(--pn-text-sm);
}

.absent {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-sm);
}

@media (max-width: 760px) {
  .row {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .detail {
    grid-column: 1 / -1;
  }

  .findings {
    padding-left: 0;
  }
}
</style>
