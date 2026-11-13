<script setup lang="ts">
import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import '@fontsource-variable/newsreader/opsz.css'
import '@fontsource-variable/newsreader/opsz-italic.css'
import './shell/theme.css'
import './ui/controls.css'
import { useThemeStore } from './stores/theme'

// Applies stored theme, density, and scale choices before the first route renders.
useThemeStore()
</script>

<template>
  <RouterView />
</template>
