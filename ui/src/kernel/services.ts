// Kernel services are built once in main.ts and provided to the Vue app.
// Stores reach them through inject(), never through module globals.
import { inject, type InjectionKey } from 'vue'
import type { ApiClient } from './api/client'
import type { AppRegistry } from './shell/registry'

export interface KernelServices {
  api: ApiClient
  apps: AppRegistry
}

export const kernelServicesKey: InjectionKey<KernelServices> = Symbol('kernel-services')

export function useKernelServices(): KernelServices {
  const services = inject(kernelServicesKey, null)
  if (!services) throw new Error('Kernel services are not provided. Build the app through main.ts.')
  return services
}
