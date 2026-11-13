<script setup lang="ts">
// How many panels review the submission. Above one, the engine runs an
// ensemble of varied panels one after another, so the cost grows with k.
const count = defineModel<number>({ required: true })
const CHOICES = [1, 2, 3, 4, 5, 6, 7, 8]
</script>

<template>
  <fieldset class="panels">
    <legend class="pn-label">How many panels</legend>
    <div class="pn-seg seg" role="radiogroup" aria-label="Number of panels">
      <label v-for="k in CHOICES" :key="k" :class="{ on: count === k }">
        <input v-model="count" type="radio" name="panels" :value="k" />{{ k }}
      </label>
    </div>
    <p v-if="count === 1" class="pn-muted note">One panel deliberates and writes the report. Start here.</p>
    <p v-else class="pn-muted note">
      An ensemble of {{ count }} varied panels runs one after another, so the review takes about {{ count }} times as long.
      Only the first panel writes a report; the ensemble shows where the panels agree and where they split.
    </p>
  </fieldset>
</template>

<style scoped>
.panels {
  border: 0;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.seg {
  align-self: flex-start;
  max-width: 100%;
}

.seg > label {
  min-width: 40px;
  font-family: var(--pn-font-mono);
  font-variant-numeric: tabular-nums;
}

.note {
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  max-width: var(--pn-measure);
}
</style>
