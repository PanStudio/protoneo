<script setup lang="ts">
// Settings › Models › Other lineup files: each one not in use, what switching to it
// would change seat by seat, and the button that makes it the lineup new reviews use.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import PButton from '../ui/PButton.vue'
import PIcon from '../ui/PIcon.vue'
import { lineupChanges, roleLabel, type Lineup } from './adapters'
import SettingsGroup from './SettingsGroup.vue'

const props = defineProps<{ active: Lineup; switching: string | null; error: string | null }>()
const emit = defineEmits<{ use: [name: string] }>()
const settings = useSettingsStore()
const others = computed(() =>
  settings.lineups.filter((l) => !l.active).map((l) => ({ ...l, changes: l.valid ? lineupChanges(props.active.roles, l.roles) : [] })),
)
</script>

<template>
  <SettingsGroup
    v-if="others.length"
    title="Other lineup files"
    :count="others.length"
    lede="In your data folder, not in use. Using one switches new reviews to it at once; reviews already running keep theirs."
  >
    <p v-if="error" class="err" role="alert">{{ error }}</p>
    <ul class="pn-rows">
      <li v-for="l in others" :key="l.name" class="other">
        <b class="pn-mono">{{ l.name }}</b>
        <template v-if="l.valid">
          <span class="pn-muted">
            <span class="pn-num">{{ l.roles.length }}</span> seats ·
            <template v-if="l.changes.length">switching changes <span class="pn-num">{{ l.changes.length }}</span></template>
            <template v-else>the same models as {{ active.name }}</template>
          </span>
          <PButton class="cmd" size="sm" :loading="switching === l.name" :disabled="switching !== null" @click="emit('use', l.name)">Use {{ l.name }}</PButton>
          <details v-if="l.changes.length" class="diff">
            <summary>Seat by seat, {{ active.name }} to {{ l.name }}</summary>
            <ul class="changes">
              <li v-for="c in l.changes" :key="c.role" class="change">
                <span class="seat">{{ roleLabel(c.role) }}</span>
                <template v-if="c.thinking">
                  <span class="same">same model</span>
                  <span class="to"><span class="pn-mono">{{ c.to }}</span>, {{ l.roles.find((x) => x.role === c.role)?.thinking ? 'now thinks first' : 'stops thinking first' }}</span>
                </template>
                <template v-else>
                  <span :class="['pn-mono', 'from', { none: !c.from }]">{{ c.from ?? 'no seat' }}</span>
                  <PIcon class="arrow" name="right" :size="12" />
                  <span :class="['pn-mono', 'to', { none: !c.to }]">{{ c.to ?? 'no seat' }}</span>
                </template>
              </li>
            </ul>
          </details>
        </template>
        <span v-else class="err">Cannot be used: {{ l.error ?? 'the file does not parse' }}</span>
      </li>
    </ul>
  </SettingsGroup>
</template>

<style scoped>
.other {
  flex-wrap: wrap;
}

.diff {
  flex-basis: 100%;
}

.diff summary {
  width: fit-content;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  cursor: pointer;
}

.diff summary:hover {
  color: var(--pn-text);
}

.changes {
  display: grid;
  grid-template-columns: max-content max-content max-content 1fr;
  gap: var(--pn-space-1) var(--pn-space-3);
  margin: var(--pn-space-3) 0 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
}

.change {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  align-items: baseline;
}

.seat {
  padding-right: var(--pn-space-2);
}

.same {
  grid-column: 2 / 4;
  color: var(--pn-text-faint);
  font-style: italic;
}

.to {
  grid-column: 4;
  min-width: 0;
  overflow-wrap: anywhere;
}

.seat {
  color: var(--pn-text);
  font-weight: 550;
}

@container shell-main (max-width: 640px) {
  .changes {
    grid-template-columns: max-content 1fr;
  }

  .from,
  .same {
    grid-column: 2;
  }

  .arrow {
    display: none;
  }

  .to {
    grid-column: 2;
  }
}

.from {
  color: var(--pn-text-faint);
  text-decoration: line-through;
  text-decoration-color: color-mix(in srgb, var(--pn-text-faint) 60%, transparent);
}

.to {
  color: var(--pn-text);
}

.none {
  font-family: inherit;
  font-style: italic;
  text-decoration: none;
}

.arrow {
  align-self: center;
  color: var(--pn-text-faint);
}

.cmd {
  flex: 0 1 auto;
  margin-left: auto;
}

.err {
  color: var(--pn-danger);
}
</style>
