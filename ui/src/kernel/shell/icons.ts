// Kernel icon set. App manifests name an icon (UIPlugin.icon); unknown names
// fall back to `app`. Each entry is SVG path data on a 24x24 grid, stroked at
// 1.6 px. Drawn in house so the set stays consistent (D-26).
export const ICONS: Readonly<Record<string, string>> = {
  app: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  document: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
  scale: 'M12 4v16M5 20h14M4 9l3-5 3 5a3 3 0 0 1-6 0M14 9l3-5 3 5a3 3 0 0 1-6 0M7 4h10',
  run: 'M7 5l12 7-12 7z',
  history: 'M4 12a8 8 0 1 0 2.3-5.6M4 4v4h4M12 8v4l3 2',
  home: 'M3 10.5 12 4l9 6.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
  runs: 'M4 6h16M4 12h10M4 18h13M18 10a2 2 0 1 1 0 4 2 2 0 0 1 0-4',
  source: 'M4 4h7v16H4zM13 4h7v16h-7z',
  program: 'M5 5h14v4H5zM5 13h6v6H5zM14 13h5v6h-5z',
  settings:
    'M12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1',
  search: 'M11 5a6 6 0 1 1 0 12 6 6 0 0 1 0-12M20 20l-4.5-4.5',
  pause: 'M8 5v14M16 5v14',
  play: 'M7 5l12 7-12 7z',
  stop: 'M6 6h12v12H6z',
  plus: 'M12 5v14M5 12h14',
  close: 'M6 6l12 12M18 6 6 18',
  down: 'M6 9l6 6 6-6',
  right: 'M9 6l6 6-6 6',
  left: 'M15 6l-6 6 6 6',
  moon: 'M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z',
  sun: 'M12 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
  chat: 'M4 5h16v11H9l-5 4z',
  edit: 'M4 20h4L19 9l-4-4L4 16z',
  export: 'M12 4v11M7 9l5-5 5 5M5 20h14',
  upload: 'M12 16V4M7 9l5-5 5 5M5 20h14',
  graph: 'M6 4a2 2 0 1 1 0 4 2 2 0 0 1 0-4M18 6a2 2 0 1 1 0 4 2 2 0 0 1 0-4M9 16a2 2 0 1 1 0 4 2 2 0 0 1 0-4M8 7l8 1M7 8l2 8M17 10l-7 7',
  check: 'M5 12.5l4.5 4.5L19 7',
  alert: 'M12 4 2.5 20h19zM12 10v4M12 17v.5',
  info: 'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18M12 11v6M12 7.5v.5',
  lock: 'M6 11h12v10H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  cloud: 'M7 18a4 4 0 0 1-.5-8A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z',
  server: 'M4 4h16v6H4zM4 14h16v6H4zM8 7h.5M8 17h.5',
  link: 'M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',
  menu: 'M4 7h16M4 12h16M4 17h16',
  copy: 'M8 8h12v12H8zM4 16V4h12',
  keyboard: 'M3 7h18v10H3zM7 10h.5M10.5 10h.5M14 10h.5M17 10h.5M8 14h8',
  pencil: 'M4 20l1-4L16 5l3 3L8 19zM14 7l3 3',
  send: 'M4 12 20 4l-6 16-3-7zM11 13l9-9',
  undo: 'M9 7 4 12l5 5M4 12h11a5 5 0 0 1 0 10h-3',
  gate: 'M12 3l9 9-9 9-9-9zM12 9v4M12 15.5v.5',
  waiting: 'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18M12 7v5l3 2',
  refresh: 'M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7',
}

export function iconPath(name: string): string {
  return ICONS[name] ?? ICONS.app ?? ''
}
