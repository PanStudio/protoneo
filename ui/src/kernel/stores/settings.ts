// Settings that have a v0.3 consumer (rule 15): model-server endpoints for
// discovery, lineups, and the
// subscription login. Secrets come back masked and are echoed back masked;
// the server restores them.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import type { components } from '../api/schema'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import type { LoadStatus } from './apps'

export type LineupSummary = components['schemas']['LineupSummary']
export type LineupChoices = components['schemas']['LineupChoices']
export type LineupSave = components['schemas']['LineupSave']
export type LoginStart = components['schemas']['LoginStart']
export type LoginStatus = components['schemas']['LoginStatus']
export type VlmTestResult = components['schemas']['VlmTestResult']

export interface EndpointSetting {
  id: string
  display_name: string
  url: string
  type: string
  enabled: boolean
  location: string
}

export interface PdfOptionsSetting {
  do_ocr: boolean
  do_formula_enrichment: boolean
}

type Json = Record<string, unknown>

export const useSettingsStore = defineStore('settings', () => {
  const { api } = useKernelServices()
  const raw = shallowRef<Json>({})
  const lineups = shallowRef<LineupSummary[]>([])
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const saving = ref(false)
  /** The lineup Settings saved last, so its swap warnings outlive the editor. */
  const lastSaved = shallowRef<LineupSummary | null>(null)

  async function load(): Promise<void> {
    status.value = 'loading'
    error.value = null
    try {
      // The lineups as /lineups lists them, from the readiness read the shell makes too.
      const [settings, ready] = await Promise.all([api.get('/api/v1/settings'), api.get('/api/v1/readiness')])
      raw.value = settings as Json
      lineups.value = ready.lineups.items
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
  }

  async function save(patch: Json): Promise<void> {
    saving.value = true
    try {
      raw.value = (await api.put('/api/v1/settings', { body: patch })) as Json
    } finally {
      saving.value = false
    }
  }

  function endpoints(): { localhost: EndpointSetting[]; lan: EndpointSetting[] } {
    return {
      localhost: (raw.value.localhost_endpoints ?? []) as EndpointSetting[],
      lan: (raw.value.lan_endpoints ?? []) as EndpointSetting[],
    }
  }

  function pdfOptions(): PdfOptionsSetting {
    const p = (raw.value.pdf_options ?? {}) as Record<string, unknown>
    return {
      do_ocr: p.do_ocr === true,
      do_formula_enrichment: p.do_formula_enrichment === true,
    }
  }

  function testVlm(body: { url?: string | null; model?: string | null; prompt?: string | null } = {}): Promise<VlmTestResult> {
    return api.post('/api/v1/settings/vlm/test', { body })
  }

  function startLogin(provider: string): Promise<LoginStart> {
    return api.post('/api/v1/providers/login', { body: { provider } })
  }

  function completeLogin(provider: string, flowId: string, codeOrUrl: string): Promise<LoginStatus> {
    return api.post('/api/v1/providers/{name}/callback', { path: { name: provider }, body: { flow_id: flowId, code_or_url: codeOrUrl } })
  }

  function loginStatus(provider: string, flowId: string): Promise<LoginStatus> {
    return api.get('/api/v1/providers/{name}/login-status', { path: { name: provider }, query: { flow_id: flowId } })
  }

  function lineupChoices(): Promise<LineupChoices> {
    return api.get('/api/v1/lineups/choices')
  }

  /** Save a lineup file (and make it active when ``body.activate``); then list them again. */
  async function saveLineup(name: string, body: LineupSave): Promise<LineupSummary> {
    const saved = await api.put('/api/v1/lineups/{name}', { path: { name }, body })
    lastSaved.value = saved
    await load()
    return saved
  }

  async function activateLineup(name: string): Promise<LineupSummary> {
    const active = await api.post('/api/v1/lineups/{name}/activate', { path: { name } })
    await load()
    return active
  }

  async function logout(provider: string): Promise<void> {
    await api.post('/api/v1/providers/{name}/logout', { path: { name: provider } })
  }

  return {
    raw,
    lineups,
    status,
    error,
    saving,
    load,
    save,
    endpoints,
    pdfOptions,
    testVlm,
    startLogin,
    completeLogin,
    loginStatus,
    logout,
    lastSaved,
    lineupChoices,
    saveLineup,
    activateLineup,
  }
})
