<script setup lang="ts">
import '@fontsource-variable/literata/opsz.css'
import '@fontsource-variable/literata/opsz-italic.css'
import '@fontsource-variable/schibsted-grotesk/wght.css'
import './shell/fonts.css'
import './shell/theme.css'
import './shell/layout.css'
import './shell/materials.css'
import './ui/controls.css'
import './shell/print.css'
import { useThemeStore } from './stores/theme'

// Applies stored theme, density, and scale choices before the first route renders.
useThemeStore()
</script>

<template>
  <RouterView />
</template>
