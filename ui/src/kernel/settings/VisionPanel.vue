<script setup lang="ts">
// Figure and equation description at intake. A vision model describes each crop
// through the gateway before the source's spans commit, and the lineup names the
// model, so this view states what is in effect and shows how descriptions appear.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import POwn from '../ui/POwn.vue'
import { modelName } from './adapters'

const settings = useSettingsStore()
const active = computed(() => settings.lineups.find((l) => l.active) ?? null)
const route = computed(() => active.value?.roles.find((r) => r.role === 'vision')?.route ?? null)
</script>

<template>
  <div class="vision pn-card">
    <p v-if="route" class="pn-prose">
      Uploaded documents have their figures and equations described by <code class="pn-mono">{{ modelName(route) }}</code>
      (<code class="pn-mono">{{ route }}</code>), the <b>vision</b> role of the <code class="pn-mono">{{ active?.name }}</code> lineup.
      The description commits with the source spans so seats can read and quote it.
    </p>
    <p v-else class="pn-muted pn-prose">
      The running lineup has no <b>vision</b> role, so figures keep a placeholder and equations stay undecoded. Add a
      <code class="pn-mono">vision</code> role to the lineup file to describe them.
    </p>
    <POwn by="source" described label="Figure 3 · described by the vision model" class="sample">
      Bar chart comparing latency across two configurations; every machine-described figure carries this hatched cap.
    </POwn>
    <p class="pn-faint note">
      A fast parse skips description. Changing the vision model gives new uploads a new source identity because the description is part of the stored spans.
    </p>
  </div>
</template>

<style scoped>
.vision {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4) var(--pn-space-5);
}

.vision .pn-prose {
  max-width: var(--pn-read-measure);
  font-size: var(--pn-text-md);
  line-height: 1.6;
}

.sample {
  padding-block: var(--pn-space-1);
}

.note {
  font-size: var(--pn-text-sm);
  max-width: var(--pn-read-measure);
}
</style>
