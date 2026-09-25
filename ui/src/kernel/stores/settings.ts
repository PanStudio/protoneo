// Settings that have a v0.3 consumer (rule 15): model-server endpoints for
// discovery, the vision endpoint for figure description, lineups, and the
// subscription login. Secrets come back masked and are echoed back masked;
// the server restores them.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import type { components } from '../api/schema'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import type { LoadStatus } from './apps'

export type LineupSummary = components['schemas']['LineupSummary']
export type LoginStart = components['schemas']['LoginStart']
export type LoginStatus = components['schemas']['LoginStatus']
export type VlmTestResult = components['schemas']['VlmTestResult']

export interface VisionSettings {
  enabled: boolean
  url: string
  model: string
  prompt: string
  temperature: number
  top_p: number
  timeout: number
  concurrency: number
}

export interface EndpointSetting {
  id: string
  display_name: string
  url: string
  type: string
  enabled: boolean
  location: string
}

type Json = Record<string, unknown>

export const useSettingsStore = defineStore('settings', () => {
  const { api } = useKernelServices()
  const raw = shallowRef<Json>({})
  const lineups = shallowRef<LineupSummary[]>([])
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const saving = ref(false)

  async function load(): Promise<void> {
    status.value = 'loading'
    error.value = null
    try {
      const [settings, lu] = await Promise.all([api.get('/api/v1/settings'), api.get('/api/v1/lineups')])
      raw.value = settings as Json
      lineups.value = lu.items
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

  function vision(): VisionSettings {
    const v = (raw.value.vlm_endpoint ?? {}) as Partial<VisionSettings>
    return {
      enabled: v.enabled === true,
      url: v.url ?? '',
      model: v.model ?? '',
      prompt: v.prompt ?? '',
      temperature: v.temperature ?? 0.1,
      top_p: v.top_p ?? 0.9,
      timeout: v.timeout ?? 120,
      concurrency: v.concurrency ?? 1,
    }
  }

  function endpoints(): { localhost: EndpointSetting[]; lan: EndpointSetting[] } {
    return {
      localhost: (raw.value.localhost_endpoints ?? []) as EndpointSetting[],
      lan: (raw.value.lan_endpoints ?? []) as EndpointSetting[],
    }
  }

  function testVision(v: Pick<VisionSettings, 'url' | 'model' | 'prompt'>): Promise<VlmTestResult> {
    return api.post('/api/v1/settings/vlm/test', { body: { url: v.url || null, model: v.model || null, prompt: v.prompt || null } })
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

  async function logout(provider: string): Promise<void> {
    await api.post('/api/v1/providers/{name}/logout', { path: { name: provider } })
  }

  return { raw, lineups, status, error, saving, load, save, vision, endpoints, testVision, startLogin, completeLogin, loginStatus, logout }
})
