<script setup lang="ts">
import './shell/fonts.css'
import '@fontsource-variable/atkinson-hyperlegible-mono'
import '@fontsource-variable/bricolage-grotesque/opsz.css'
import '@fontsource-variable/newsreader/opsz.css'
import '@fontsource-variable/newsreader/opsz-italic.css'
import './shell/theme.css'
import './shell/layout.css'
import './shell/materials.css'
import './ui/controls.css'
import { useThemeStore } from './stores/theme'

// Applies stored theme, density, and scale choices before the first route renders.
useThemeStore()
</script>

<template>
  <RouterView />
</template>
