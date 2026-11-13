<script setup lang="ts">
// Text the reader or a model wrote, in one place so a richer renderer (math,
// code, markdown) can replace plain text for notes and answers at once.
defineProps<{ text: string }>()
</script>

<template>
  <p class="text">{{ text }}</p>
</template>

<style scoped>
.text {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
