<script setup lang="ts">
// Your question, in ink on your raised ground, with where you asked it. A
// suggested question runs on with how to answer it, so a long one shows its
// first lines, which are what was asked, until opened.
import { computed, ref } from 'vue'
import ReadingText from './ReadingText.vue'

const props = defineProps<{ question: string; where: string; quote: string | null }>()
const long = computed(() => props.question.length > 240)
const whole = ref(false)
</script>

<template>
  <div class="asked">
    <p class="by"><span class="pn-sign pn-sign--ink" aria-hidden="true" />You asked <span class="meta">{{ where }}</span></p>
    <q v-if="quote" class="about">{{ quote }}</q>
    <ReadingText :class="['question', { clamp: long && !whole }]" :text="question" />
    <button v-if="long" type="button" class="more" :aria-expanded="whole" @click="whole = !whole">{{ whole ? 'Less' : 'All of it' }}</button>
  </div>
</template>

<style scoped>
.asked {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  align-self: flex-end;
  max-width: min(100%, 52ch);
  padding: var(--pn-space-2) var(--pn-space-3) var(--pn-space-3);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

.by {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  margin: 0;
  color: var(--pn-ink);
  font-size: var(--pn-text-xs);
  font-weight: 600;
}

.meta {
  color: var(--pn-text-muted);
  font-weight: 400;
}

.about {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  color: var(--pn-text-muted);
  font: italic 400 var(--pn-text-sm) / 1.45 var(--pn-font-source);
}

.question {
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 550;
  line-height: 1.4;
  letter-spacing: -0.006em;
}

.question.clamp {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  overflow: hidden;
}

.more {
  align-self: flex-start;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-xs) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}
</style>
