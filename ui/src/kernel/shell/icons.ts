// Kernel icon set. App manifests name an icon (UIPlugin.icon); unknown names
// fall back to `app`. Each entry is SVG path data on a 24x24 grid, stroked.
export const ICONS: Readonly<Record<string, string>> = {
  app: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  document: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
  scale: 'M12 4v16M5 20h14M4 9l3-5 3 5a3 3 0 0 1-6 0M14 9l3-5 3 5a3 3 0 0 1-6 0M7 4h10',
  run: 'M7 5l12 7-12 7z',
  history: 'M4 12a8 8 0 1 0 2.3-5.6M4 4v4h4M12 8v4l3 2',
  legacy: 'M4 7h16v12H4zM4 7l2-3h12l2 3M10 11h4',
}

export function iconPath(name: string): string {
  return ICONS[name] ?? ICONS.app ?? ''
}
