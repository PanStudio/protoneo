<script setup lang="ts">
// What the venue's call for papers states: the rules intake compliance
// checks, then topics, what the committee assesses, and the rules verbatim.
import POwn from '../../../kernel/ui/POwn.vue'
import type { VenueProfile } from './store'

defineProps<{ venue: VenueProfile }>()
</script>

<template>
  <div class="venue">
    <dl class="facts">
      <div>
        <dt>Page limit</dt>
        <dd v-if="venue.page_limit">{{ venue.page_limit }} pages, references {{ venue.references_count_toward_limit ? 'included' : 'not counted' }}</dd>
        <dd v-else class="pn-faint">None stated</dd>
      </div>
      <div>
        <dt>Anonymity</dt>
        <dd>{{ venue.double_blind ? 'Double-blind. Author names and affiliations must not appear.' : 'Not double-blind' }}</dd>
      </div>
      <div>
        <dt>References</dt>
        <dd v-if="venue.references_need_link || venue.references_need_all_authors">
          Each needs {{ [venue.references_need_all_authors && 'every author named (no “et al.”)', venue.references_need_link && 'a DOI or link'].filter(Boolean).join(' and ') }}
        </dd>
        <dd v-else class="pn-faint">No requirement stated</dd>
      </div>
    </dl>
    <p class="pn-faint note">Intake checks every submission against these three rules before a panel reads it.</p>

    <details v-if="venue.topics.length" class="block">
      <summary><span class="pn-label">Topics</span> <span class="pn-faint">{{ venue.topics.length }}</span></summary>
      <ul class="topics pn-own--source">
        <li v-for="t in venue.topics" :key="t">
          <b>{{ t.split(':')[0] }}</b><span v-if="t.includes(':')" class="pn-muted">{{ t.slice(t.indexOf(':') + 1) }}</span>
        </li>
      </ul>
    </details>
    <div v-if="venue.assessment_aspects.length" class="block">
      <span class="pn-label">What the committee assesses</span>
      <ul class="aspects">
        <li v-for="a in venue.assessment_aspects" :key="a">
          <b class="aspect">{{ a.split('.')[0] }}</b>
          <POwn by="source" inline>{{ a.includes('.') ? a.slice(a.indexOf('.') + 1).trim() : '' }}</POwn>
        </li>
      </ul>
    </div>
    <details v-if="venue.submission_rules.length" class="block">
      <summary><span class="pn-label">Submission rules, as the call states them</span> <span class="pn-faint">{{ venue.submission_rules.length }}</span></summary>
      <ol class="rules pn-own--source">
        <li v-for="r in venue.submission_rules" :key="r">{{ r }}</li>
      </ol>
    </details>
  </div>
</template>

<style scoped>
.venue {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* The three rules intake checks, ruled apart in one band. */
.facts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 0;
  border-bottom: 1px solid var(--pn-border);
}

.facts > div {
  padding: 0 var(--pn-space-4) var(--pn-space-4) 0;
}

.facts > div + div {
  padding-left: var(--pn-space-4);
  border-left: 1px solid var(--pn-border);
}

dt {
  font-size: var(--pn-text-xs);
  font-weight: 550;
  font-stretch: 92%;
  color: var(--pn-text-muted);
  margin-bottom: 4px;
}

dd {
  margin: 0;
  font-weight: 500;
}

.note {
  font-size: var(--pn-text-sm);
}

.block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

summary {
  cursor: pointer;
  min-height: 40px;
  display: flex;
  align-items: center;
  gap: 8px;
}

ul,
ol {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: var(--pn-text-sm);
  max-width: 110ch;
}

.topics,
.aspects {
  list-style: none;
  padding: 0;
}

.topics li {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.aspects {
  gap: 0;
  border-top: 1px solid var(--pn-border);
}

.aspects li {
  display: grid;
  grid-template-columns: minmax(0, 220px) minmax(0, 1fr);
  gap: var(--pn-space-4);
  align-items: baseline;
  padding: var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
}

.aspect {
  font-weight: 550;
  letter-spacing: -0.006em;
}

.rules {
  padding-left: 20px;
}
/* The call's own words, at reading size; the criterion quotes stay a notch quieter. */
.rules, .topics { font-family: var(--pn-font-source); font-size: var(--pn-text-read); line-height: 1.5; }
.aspects :deep(q) { color: var(--pn-text-muted); font-size: var(--pn-text-md); line-height: 1.45; }

@container shell-main (max-width: 760px) {
  .facts {
    grid-template-columns: minmax(0, 1fr);
    border-bottom: 0;
  }

  .facts > div,
  .facts > div + div {
    padding: var(--pn-space-3) 0;
    border-left: 0;
    border-bottom: 1px solid var(--pn-border);
  }

  .aspects li {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }
}
</style>
