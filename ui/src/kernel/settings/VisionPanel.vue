<script setup lang="ts">
// Figure and equation description at intake. A vision model describes each crop
// through the gateway before the source's spans commit, and the lineup names the
// model, so this view only says what is in effect.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'

const settings = useSettingsStore()
const active = computed(() => settings.lineups.find((l) => l.active) ?? null)
const route = computed(() => active.value?.roles.find((r) => r.role === 'vision')?.route ?? null)
</script>

<template>
  <div class="vision">
    <p v-if="route">
      Uploaded documents have their figures and equations described by <code class="pn-mono">{{ route }}</code>, the <b>vision</b> role of the {{ active?.name }} lineup. The description becomes part of the
      source, so panelists read and cite it, and it is labeled as machine-generated wherever it appears.
    </p>
    <p v-else class="pn-muted">
      The running lineup has no <b>vision</b> role, so figures keep a placeholder and equations stay undecoded. Add the role to the lineup file to describe them.
    </p>
    <p class="pn-faint">A fast parse skips description. Changing the model gives new uploads a new source, because the description is part of what the source is.</p>
  </div>
</template>

<style scoped>
.vision {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  max-width: var(--pn-reading-measure);
}

.vision p {
  margin: 0;
}
</style>
