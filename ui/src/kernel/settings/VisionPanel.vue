<script setup lang="ts">
// Figure and equation description at intake. A vision model describes each crop
// through the gateway before the source's spans commit, and the lineup names the
// model, so this view states what is in effect and shows how descriptions appear.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import POwn from '../ui/POwn.vue'
import PStatus from '../ui/PStatus.vue'
import { modelName, whereOfRole, WHERE_LABEL } from './adapters'

const settings = useSettingsStore()
const system = useSystemStore()
const active = computed(() => settings.lineups.find((l) => l.active) ?? null)
const route = computed(() => active.value?.roles.find((r) => r.role === 'vision')?.route ?? null)
const where = computed(() => {
  const r = system.lineup?.roles.find((x) => x.role === 'vision')
  return r ? WHERE_LABEL[whereOfRole(r)] : null
})
</script>

<template>
  <div class="vision">
    <div class="pn-rows">
      <div class="state-row">
        <span class="k">In use</span>
        <span v-if="route" class="v">
          <span class="pn-mono">{{ modelName(route) }}</span>
          <span v-if="where" class="pn-faint">{{ where }}</span>
          <span class="pn-faint">the vision seat of <span class="pn-mono">{{ active?.name }}</span></span>
        </span>
        <span v-else class="v pn-muted">No vision seat in the lineup</span>
        <PStatus :status="route ? 'ready' : 'skipped'" :label="route ? 'Describing' : 'Figures keep a placeholder'" />
      </div>
    </div>
    <p class="say">
      <template v-if="route">The description is stored with the source, so seats read and quote it like any other text.</template>
      <template v-else>Add a <code class="pn-mono">vision</code> seat to the lineup file to describe figures and decode equations.</template>
    </p>
    <POwn by="source" described label="Figure 3 · described by the vision model" class="sample">
      Bar chart comparing latency across two configurations. Every machine-described figure carries this hatched cap.
    </POwn>
    <p class="pn-faint note">
      A fast parse skips description. Changing the vision model gives new uploads a new source identity, because the description is part of what is stored.
    </p>
  </div>
</template>

<style scoped>
.vision {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.vision > .pn-rows {
  border-top: 1px solid var(--pn-border);
}

.state-row {
  flex-wrap: wrap;
}

.k {
  width: 120px;
  color: var(--pn-text-muted);
}

.v {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
  min-width: 0;
}

.say {
  max-width: 66ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.sample {
  padding-block: var(--pn-space-1);
}

.note {
  font-size: var(--pn-text-sm);
  max-width: var(--pn-read-measure);
}

/* A phone has no room for three columns: the label and its status share the
   first line and the model takes the full width under them. */
@media (max-width: 560px) {
  .k {
    flex: 1;
    width: auto;
  }

  .v {
    order: 1;
    flex-basis: 100%;
  }
}
</style>
