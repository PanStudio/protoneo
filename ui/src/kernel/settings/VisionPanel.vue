<script setup lang="ts">
// Figure description during PDF parsing: a vision model describes each figure
// and table so panelists can cite them. Uploads use it unless they ask for a
// fast parse.
import { reactive, ref, watch } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore, type VisionSettings, type VlmTestResult } from '../stores/settings'
import { useToastsStore } from '../stores/toasts'
import PButton from '../ui/PButton.vue'

const settings = useSettingsStore()
const toasts = useToastsStore()
const form = reactive<VisionSettings>(settings.vision())
const result = ref<VlmTestResult | null>(null)
const testing = ref(false)
const error = ref<string | null>(null)

watch(() => settings.raw, () => Object.assign(form, settings.vision()))

async function save(): Promise<void> {
  error.value = null
  try {
    await settings.save({ vlm_endpoint: { ...form } })
    toasts.push('Figure description settings saved', 'ok')
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
}

async function test(): Promise<void> {
  testing.value = true
  result.value = null
  try {
    result.value = await settings.testVision(form)
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    testing.value = false
  }
}
</script>

<template>
  <form class="vision" @submit.prevent="save">
    <label class="pn-check"><input v-model="form.enabled" type="checkbox" />Describe figures and tables when parsing PDFs</label>
    <div class="grid">
      <label class="f wide"><span>Endpoint</span><input v-model="form.url" class="pn-input pn-mono" placeholder="http://edge:8080/v1" :disabled="!form.enabled" /></label>
      <label class="f"><span>Model</span><input v-model="form.model" class="pn-input pn-mono" :disabled="!form.enabled" /></label>
      <label class="f full"><span>Instruction</span><textarea v-model="form.prompt" class="pn-input" rows="3" :disabled="!form.enabled" /></label>
      <label class="f"><span>Temperature</span><input v-model.number="form.temperature" type="number" step="0.05" min="0" max="2" class="pn-input" :disabled="!form.enabled" /></label>
      <label class="f"><span>Top-p</span><input v-model.number="form.top_p" type="number" step="0.05" min="0" max="1" class="pn-input" :disabled="!form.enabled" /></label>
      <label class="f"><span>Timeout, seconds</span><input v-model.number="form.timeout" type="number" min="5" class="pn-input" :disabled="!form.enabled" /></label>
      <label class="f"><span>Figures at once</span><input v-model.number="form.concurrency" type="number" min="1" max="8" class="pn-input" :disabled="!form.enabled" /></label>
    </div>
    <div class="actions">
      <PButton type="submit" variant="primary" :loading="settings.saving">Save</PButton>
      <PButton icon="play" :disabled="!form.url || !form.model" :loading="testing" @click="test">Test with a sample chart</PButton>
    </div>
    <p v-if="error" class="err" role="alert">{{ error }}</p>
    <div v-if="result" :class="['result', result.ok ? 'ok' : 'bad']">
      <b>{{ result.ok ? `${result.model} answered in ${result.seconds.toFixed(1)} s` : 'The test failed' }}</b>
      <p class="pn-read">{{ result.ok ? result.description : result.error }}</p>
    </div>
  </form>
</template>

<style scoped>
.vision {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 820px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.wide {
  grid-column: span 3;
}

.full {
  grid-column: 1 / -1;
}

.actions {
  display: flex;
  gap: 8px;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.result {
  padding: 10px 12px;
  border: 1px solid;
  font-size: var(--pn-text-sm);
}

.result p {
  font-size: 15px;
  margin-top: 4px;
}

.ok {
  border-color: var(--pn-ok);
  background: var(--pn-ok-soft);
}

.bad {
  border-color: var(--pn-danger);
  background: var(--pn-danger-soft);
}

@media (max-width: 700px) {
  .grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .wide {
    grid-column: 1 / -1;
  }
}
</style>
