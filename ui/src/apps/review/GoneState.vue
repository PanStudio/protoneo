<script setup lang="ts">
// A review, paper or program the server says is not there: the kernel's calm
// gone state, pointing back to the papers.
import type { RouteLocationRaw } from 'vue-router'
import PGone from '../../kernel/ui/PGone.vue'

withDefaults(defineProps<{ what: string; list?: { label: string; to: RouteLocationRaw } }>(), {
  list: () => ({ label: 'All reviews', to: { name: 'review-list' } }),
})
</script>

<template>
  <PGone :what="what" :back="{ label: 'Open papers', to: { name: 'review-queue' } }" :also="list" untouched="Your other papers and reviews are untouched." />
</template>
