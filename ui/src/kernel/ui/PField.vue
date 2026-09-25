<script setup lang="ts">
import { useId } from 'vue'

withDefaults(defineProps<{ label: string; hint?: string; error?: string | null; optional?: boolean }>(), {
  hint: undefined,
  error: null,
})
const id = useId()
</script>

<template>
  <div class="pn-field">
    <label :for="id" class="label">
      {{ label }}<span v-if="optional" class="optional">optional</span>
    </label>
    <slot :id="id" :invalid="!!error" />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="hint" class="hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.pn-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

.label {
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.optional {
  margin-left: 6px;
  color: var(--pn-text-faint);
  font-weight: 400;
}

.hint {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.error {
  font-size: var(--pn-text-sm);
  color: var(--pn-danger);
}
</style>
