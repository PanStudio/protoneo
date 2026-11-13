<script setup lang="ts">
withDefaults(defineProps<{ lines?: number; height?: string }>(), { lines: 3, height: undefined })
</script>

<template>
  <div class="pn-skeleton" role="status" aria-busy="true" aria-label="Loading">
    <div v-if="height" class="bar" :style="{ height }" />
    <template v-else>
      <div v-for="i in lines" :key="i" class="bar" :style="{ width: i === lines ? '62%' : '100%' }" />
    </template>
  </div>
</template>

<style scoped>
.pn-skeleton {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.bar {
  height: 12px;
  background: linear-gradient(90deg, var(--pn-surface-muted) 0%, var(--pn-border) 50%, var(--pn-surface-muted) 100%);
  background-size: 200% 100%;
  animation: shimmer 1.4s linear infinite;
}

@keyframes shimmer {
  from {
    background-position: 200% 0;
  }
  to {
    background-position: -200% 0;
  }
}
</style>
