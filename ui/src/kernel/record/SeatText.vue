<script setup lang="ts">
// Text a seat wrote, its "Panelist A" mentions of the others named as the seats
// they were in that writer's view. Plain text where nothing resolves.
import { useRecord } from './context'
import { seatNodes } from './seats'

const props = defineProps<{ text: string; speaker?: string | null }>()
const record = useRecord()
const Render = () => seatNodes(props.text, props.speaker, record)
</script>

<template><Render /></template>
