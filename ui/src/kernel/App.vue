<script setup lang="ts">
import './shell/theme.css'
import './ui/controls.css'
import { useThemeStore } from './stores/theme'

// Applies the stored theme choice before the first route renders.
useThemeStore()
</script>

<template>
  <RouterView />
</template>
