<script setup lang="ts">
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
</script>

<template>
  <PPage title="Page not found">
    <PEmpty title="No page matches this address" icon="search">
      Check the URL or return to the home page.
      <template #actions>
        <PButton variant="primary" to="/">Open home</PButton>
      </template>
    </PEmpty>
  </PPage>
</template>
