<script setup lang="ts">
import { computed, type Component } from 'vue'
import {
  ArrowUp,
  BookOpen,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Cloud,
  Columns2,
  Command,
  Copy,
  Download,
  ExternalLink,
  FileText,
  GitFork,
  Highlighter,
  History,
  House,
  Info,
  Kanban,
  Keyboard,
  LayoutGrid,
  Link2,
  ListTree,
  Lock,
  Menu,
  MessageSquare,
  Moon,
  Network,
  Pause,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Scale,
  Search,
  Server,
  Settings,
  SlidersHorizontal,
  Square,
  StickyNote,
  Sun,
  Trash2,
  TriangleAlert,
  Upload,
  X,
} from 'lucide-vue-next'

const props = withDefaults(defineProps<{ name: string; size?: number }>(), { size: 16 })

const LUCIDE_BY_NAME: Readonly<Record<string, Component>> = {
  app: LayoutGrid,
  document: FileText,
  scale: Scale,
  run: Play,
  history: History,
  home: House,
  runs: ListTree,
  source: Columns2,
  program: Kanban,
  settings: Settings,
  search: Search,
  pause: Pause,
  play: Play,
  stop: Square,
  plus: Plus,
  close: X,
  down: ChevronDown,
  right: ChevronRight,
  left: ChevronLeft,
  moon: Moon,
  sun: Sun,
  chat: MessageSquare,
  edit: Pencil,
  export: Download,
  upload: Upload,
  graph: GitFork,
  check: Check,
  alert: TriangleAlert,
  info: Info,
  lock: Lock,
  cloud: Cloud,
  server: Server,
  network: Network,
  link: Link2,
  menu: Menu,
  copy: Copy,
  refresh: RefreshCw,
  command: Command,
  keyboard: Keyboard,
  book: BookOpen,
  note: StickyNote,
  sliders: SlidersHorizontal,
  external: ExternalLink,
  trash: Trash2,
  send: ArrowUp,
  mark: Highlighter,
}

const icon = computed(() => LUCIDE_BY_NAME[props.name] ?? LayoutGrid)
</script>

<template>
  <component :is="icon" class="pn-icon" :size="size" :stroke-width="1.6" aria-hidden="true" />
</template>

<style scoped>
.pn-icon {
  flex: none;
}
</style>
