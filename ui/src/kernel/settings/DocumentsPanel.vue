<script setup lang="ts">
// Settings › Documents: PDF parsing options (Docling OCR and formula
// enrichment) and figure description through the vision role.
import { computed, ref } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore } from '../stores/settings'
import { useToastsStore } from '../stores/toasts'
import VisionPanel from './VisionPanel.vue'

const settings = useSettingsStore()
const toasts = useToastsStore()
const pdf = computed(() => settings.pdfOptions())
const error = ref<string | null>(null)

async function togglePdf(key: 'do_ocr' | 'do_formula_enrichment', checked: boolean): Promise<void> {
  error.value = null
  try {
    await settings.save({ pdf_options: { ...pdf.value, [key]: checked } })
    toasts.push('Updated document parsing options', 'ok')
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
}
</script>

<template>
  <div class="docs">
    <section class="block" aria-labelledby="parse-h">
      <div class="pn-section-rule">
        <h2 id="parse-h">Document parsing</h2>
        <p class="pn-muted sub">Docling segments PDF, Markdown, text and LaTeX inputs into citable spans locally on this machine.</p>
      </div>
      <label class="pn-check opt">
        <input
          type="checkbox"
          :checked="pdf.do_ocr"
          :disabled="settings.saving"
          @change="togglePdf('do_ocr', ($event.target as HTMLInputElement).checked)"
        />
        <span class="col">
          <b>Run optical character recognition on scanned PDFs</b>
          <span class="pn-muted detail">Extracts text from rasterized pages when a PDF carries no embedded text layer.</span>
        </span>
      </label>
      <label class="pn-check opt">
        <input
          type="checkbox"
          :checked="pdf.do_formula_enrichment"
          :disabled="settings.saving"
          @change="togglePdf('do_formula_enrichment', ($event.target as HTMLInputElement).checked)"
        />
        <span class="col">
          <b>Enrich mathematical formulas during parsing</b>
          <span class="pn-muted detail">Decodes inline and display equations into structured text spans; adds parse time per page.</span>
        </span>
      </label>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
    </section>

    <section class="block" aria-labelledby="vision-h">
      <div class="pn-section-rule">
        <h2 id="vision-h">Figure and equation description</h2>
        <p class="pn-muted sub">Describes visual crops before spans commit so seats can quote and verify them.</p>
      </div>
      <VisionPanel />
    </section>
  </div>
</template>

<style scoped>
.docs {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.block {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

h2 {
  font-size: var(--pn-text-lg);
}

.sub {
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-sm);
}

.opt {
  padding: var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.detail {
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
