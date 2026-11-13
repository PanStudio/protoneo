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
      <div class="pn-section-head">
        <div>
          <h2 id="parse-h">Document parsing</h2>
          <p>Docling segments PDF, Markdown, text and LaTeX inputs into citable spans locally on this machine.</p>
        </div>
      </div>
      <label class="opt pn-card">
        <span class="col">
          <b>Run optical character recognition on scanned PDFs</b>
          <span class="detail">Extracts text from rasterized pages when a PDF carries no embedded text layer.</span>
        </span>
        <input
          class="pn-switch"
          type="checkbox"
          :checked="pdf.do_ocr"
          :disabled="settings.saving"
          @change="togglePdf('do_ocr', ($event.target as HTMLInputElement).checked)"
        />
      </label>
      <label class="opt pn-card">
        <span class="col">
          <b>Enrich mathematical formulas during parsing</b>
          <span class="detail">Decodes inline and display equations into structured text spans; adds parse time per page.</span>
        </span>
        <input
          class="pn-switch"
          type="checkbox"
          :checked="pdf.do_formula_enrichment"
          :disabled="settings.saving"
          @change="togglePdf('do_formula_enrichment', ($event.target as HTMLInputElement).checked)"
        />
      </label>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
    </section>

    <section class="block" aria-labelledby="vision-h">
      <div class="pn-section-head">
        <div>
          <h2 id="vision-h">Figure and equation description</h2>
          <p>Describes visual crops before spans commit so seats can quote and verify them.</p>
        </div>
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
  gap: var(--pn-space-2);
}

.block > .pn-section-head {
  margin-bottom: var(--pn-space-2);
}

.opt {
  display: flex;
  align-items: center;
  gap: var(--pn-space-5);
  padding: var(--pn-space-4);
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
  letter-spacing: -0.01em;
}

.detail {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
