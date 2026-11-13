<script setup lang="ts">
// Settings › Documents: how a source is read when you add it. Two switches
// for PDF reading (text recognition, formulas), then figure description
// through the lineup's vision seat.
import { computed, ref } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore } from '../stores/settings'
import { useToastsStore } from '../stores/toasts'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'
import VisionPanel from './VisionPanel.vue'

const settings = useSettingsStore()
const toasts = useToastsStore()
const pdf = computed(() => settings.pdfOptions())
const error = ref<string | null>(null)

const options: { key: 'do_ocr' | 'do_formula_enrichment'; title: string; say: string; cost: string }[] = [
  {
    key: 'do_ocr',
    title: 'Recognize text on scanned pages',
    say: 'A scanned PDF has pictures of pages and no text. With this on, the words are read off the pictures so they can be quoted.',
    cost: 'Slower to add scanned files.',
  },
  {
    key: 'do_formula_enrichment',
    title: 'Read formulas as text',
    say: 'Equations become text that can be quoted and checked, instead of an image.',
    cost: 'Adds time to every page.',
  },
]

async function togglePdf(key: 'do_ocr' | 'do_formula_enrichment', checked: boolean): Promise<void> {
  error.value = null
  try {
    await settings.save({ pdf_options: { ...pdf.value, [key]: checked } })
    toasts.push('Saved how documents are read', 'ok')
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
}
</script>

<template>
  <section class="set-panel" aria-labelledby="set-documents-h">
    <SettingsHead section="documents">
      <template #meta><span>Applies to sources you add from now on. Sources already read stay as they are.</span></template>
    </SettingsHead>

    <SettingsGroup title="Reading PDFs" lede="Docling cuts PDF, Markdown, text and LaTeX into quotable spans, here on this machine.">
      <ul class="pn-rows">
        <li v-for="o in options" :key="o.key" class="opt">
          <label class="opt-label">
            <span class="col">
              <b>{{ o.title }}</b>
              <span class="say">{{ o.say }}</span>
              <span class="cost">{{ o.cost }}</span>
            </span>
            <span class="state">{{ pdf[o.key] ? 'On' : 'Off' }}</span>
            <input
              class="pn-switch"
              type="checkbox"
              :checked="pdf[o.key]"
              :disabled="settings.saving"
              @change="togglePdf(o.key, ($event.target as HTMLInputElement).checked)"
            />
          </label>
        </li>
      </ul>
      <p v-if="error" class="err" role="alert">Not saved: {{ error }}</p>
    </SettingsGroup>

    <SettingsGroup title="Describing figures and equations" lede="A vision model describes each figure as the source comes in, so seats can quote and check it.">
      <VisionPanel />
    </SettingsGroup>
  </section>
</template>

<style scoped>
.opt {
  padding: 0;
}

.opt-label {
  flex: 1;
  display: flex;
  align-items: flex-start;
  gap: var(--pn-space-4);
  padding: var(--pn-space-4) 0;
  cursor: pointer;
}

.col {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.col b {
  font-weight: 600;
}

.say {
  max-width: 64ch;
  color: var(--pn-text-muted);
}

.cost {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.state {
  flex: none;
  margin-top: 1px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
