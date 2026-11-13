// The settings sections in reading order: what each one is called in the nav,
// its heading, and one sentence on what it controls for you. The ids are the
// `/settings/:section` param and must stay stable (the command palette links them).

export type SettingsSectionId =
  | 'readiness'
  | 'models'
  | 'endpoints'
  | 'subscriptions'
  | 'documents'
  | 'appearance'
  | 'storage'

export interface SettingsSection {
  id: SettingsSectionId
  label: string
  title: string
  lede: string
}

export const SECTIONS: readonly SettingsSection[] = [
  {
    id: 'readiness',
    label: 'Readiness',
    title: 'Readiness',
    lede: 'Whether the machines you drive can answer. The model gateway is asked each time you check; the nodes behind it, your sign-ins and figure reading follow from what it reports.',
  },
  {
    id: 'models',
    label: 'Models',
    title: 'Models',
    lede: 'Which model fills each seat, where it runs and whether it is ready. The lineup file decides; this page shows what it decided.',
  },
  {
    id: 'endpoints',
    label: 'Endpoints',
    title: 'Endpoints',
    lede: 'Model servers on this machine or your local network that ProtoNeo may ask for models. Nothing reaches the cloud through them.',
  },
  {
    id: 'subscriptions',
    label: 'Subscriptions',
    title: 'Subscriptions',
    lede: 'Cloud sign-ins that let seats use a provider’s models on your own plan. Optional: local models work without them.',
  },
  {
    id: 'documents',
    label: 'Documents',
    title: 'Documents',
    lede: 'How a source is read when you add it: text recognition, formulas, and descriptions of its figures.',
  },
  {
    id: 'appearance',
    label: 'Appearance',
    title: 'Appearance',
    lede: 'How the desk looks in this browser: light or dark, roomy or dense, and the size of the type.',
  },
  {
    id: 'storage',
    label: 'Storage',
    title: 'Storage and access',
    lede: 'Where your work is kept, who can reach it, and when anything leaves this machine.',
  },
]

export const SECTION_BY_ID: Readonly<Record<SettingsSectionId, SettingsSection>> = Object.fromEntries(
  SECTIONS.map((s) => [s.id, s]),
) as Record<SettingsSectionId, SettingsSection>

/** The legacy `?tab=` names, mapped onto sections. */
export const LEGACY_TABS: Readonly<Record<string, SettingsSectionId>> = {
  models: 'models',
  accounts: 'subscriptions',
  servers: 'endpoints',
  documents: 'documents',
  privacy: 'storage',
}

export function sectionPath(id: SettingsSectionId): string {
  return id === 'readiness' ? '/settings' : `/settings/${id}`
}
