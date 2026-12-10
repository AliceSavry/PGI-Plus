import React from "react";

const paths: Record<string, React.ReactNode> = {
  home: <path d="M3 8.8 10 3l7 5.8V17h-4.6v-5H7.6v5H3V8.8Z" />,
  board: (
    <>
      <rect x="3" y="3.5" width="3.8" height="13" rx="1" />
      <rect x="8.1" y="3.5" width="3.8" height="9" rx="1" />
      <rect x="13.2" y="3.5" width="3.8" height="11" rx="1" />
    </>
  ),
  timeline: (
    <>
      <path d="M3 6h8M6 10h9M4 14h8M10 18h6" />
      <circle cx="13.5" cy="6" r="1.1" />
      <circle cx="17" cy="14" r="1.1" />
    </>
  ),
  table: (
    <>
      <rect x="3" y="3.5" width="14" height="13" rx="1.6" />
      <path d="M3 7.6h14M3 11.8h14M7.7 7.6v8.9" />
    </>
  ),
  doc: (
    <>
      <path d="M5 2.8h6l4 4V17H5V2.8Z" />
      <path d="M11 2.8v4h4M7.6 11h5M7.6 13.8h3.4" />
    </>
  ),
  chart: (
    <>
      <path d="M3 17V4M3 17h14" />
      <path d="M6.6 13.6V9M10 13.6V6.5M13.4 13.6v-3" />
    </>
  ),
  diagram: (
    <>
      <rect x="7.4" y="2.6" width="5.2" height="4" rx="1" />
      <rect x="2.4" y="13.4" width="5.2" height="4" rx="1" />
      <rect x="7.4" y="13.4" width="5.2" height="4" rx="1" />
      <rect x="12.4" y="13.4" width="5.2" height="4" rx="1" />
      <path d="M10 6.6v3.1M10 9.7H5v3.7M10 9.7h5v3.7M10 9.7v3.7" />
    </>
  ),
  pencil: (
    <>
      <path d="m13.4 3.3 3.3 3.3L7 16.3l-4.2.9.9-4.2L13.4 3.3Z" />
      <path d="m11.6 5.1 3.3 3.3" />
    </>
  ),
  presentation: (
    <>
      <rect x="2.8" y="3.2" width="14.4" height="9.6" rx="1.4" />
      <path d="M5.4 10.2V8M8.2 10.2V5.9M11 10.2V7.3M13.8 10.2V6.6" />
      <path d="M10 12.8v2.4M7 17.4l3-2.2 3 2.2" />
    </>
  ),
  upload: (
    <path d="M10 16V5m0 0 3.7 3.7M10 5 6.3 8.7M3.6 16.4h12.8" />
  ),
  search: (
    <>
      <circle cx="9" cy="9" r="5.2" />
      <path d="m13 13 4 4" />
    </>
  ),
  plus: <path d="M10 4v12M4 10h12" />,
  chevronDown: <path d="m5.5 8 4.5 4.5L14.5 8" />,
  chevronUp: <path d="m5.5 12 4.5-4.5L14.5 12" />,
  chevronRight: <path d="m8 5.5 4.5 4.5L8 14.5" />,
  chevronLeft: <path d="m12 5.5-4.5 4.5 4.5 4.5" />,
  menu: <path d="M3.5 6h13M3.5 10h13M3.5 14h13" />,
  more: (
    <>
      <circle cx="4.5" cy="10" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="10" cy="10" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="15.5" cy="10" r="1.1" fill="currentColor" stroke="none" />
    </>
  ),
  star: <path d="m10 3 2.2 4.5 4.8.7-3.5 3.4.8 4.9-4.3-2.3-4.3 2.3.8-4.9L3 8.2l4.8-.7L10 3Z" />,
  share: (
    <>
      <circle cx="14.5" cy="5" r="2.2" />
      <circle cx="5.5" cy="10" r="2.2" />
      <circle cx="14.5" cy="15" r="2.2" />
      <path d="m7.4 9 5.2-2.9M7.4 11l5.2 2.9" />
    </>
  ),
  close: <path d="m5 5 10 10M15 5 5 15" />,
  trash: (
    <>
      <path d="M4 5.5h12M7.5 5.5V3.8h5v1.7M5.5 5.5l.8 11h7.4l.8-11M8.4 8.5v5M11.6 8.5v5" />
    </>
  ),
  settings: (
    <>
      <circle cx="10" cy="10" r="2.6" />
      <path d="M10 2.8v1.7M10 15.5v1.7M2.8 10h1.7M15.5 10h1.7M4.9 4.9l1.2 1.2M13.9 13.9l1.2 1.2M15.1 4.9l-1.2 1.2M6.1 13.9l-1.2 1.2" />
    </>
  ),
  calendar: (
    <>
      <rect x="3.3" y="4.5" width="13.4" height="12" rx="1.6" />
      <path d="M3.3 8h13.4M6.8 2.8v3.1M13.2 2.8v3.1" />
    </>
  ),
  check: <path d="m4.5 10.2 3.7 3.7 7.3-8" />,
  clock: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M10 6v4.3l3 1.7" />
    </>
  ),
  arrowRight: <path d="M3.5 10h12M11 5.5l4.5 4.5L11 14.5" />,
  arrowUpRight: <path d="M5 15 15 5M8 5h7v7" />,
  filter: <path d="M3 5h14l-5.3 6v5l-3.4-1.6V11L3 5Z" />,
  sort: <path d="M6 4v12M3 7l3-3 3 3M14 16V4M11 13l3 3 3-3" />,
  sparkles: (
    <>
      <path d="M10 3c.5 3.4 1.6 4.5 5 5-3.4.5-4.5 1.6-5 5-.5-3.4-1.6-4.5-5-5 3.4-.5 4.5-1.6 5-5Z" />
      <path d="M15.2 13c.3 1.6.7 2 2.3 2.3-1.6.3-2 .7-2.3 2.3-.3-1.6-.7-2-2.3-2.3 1.6-.3 2-.7 2.3-2.3Z" />
    </>
  ),
  link: (
    <>
      <path d="m8.4 11.6-1.1 1a3.1 3.1 0 0 1-4.4-4.4l2.2-2.2a3.1 3.1 0 0 1 4.4 0M11.6 8.4l1.1-1a3.1 3.1 0 0 1 4.4 4.4l-2.2 2.2a3.1 3.1 0 0 1-4.4 0" />
      <path d="m7.2 12.8 5.6-5.6" />
    </>
  ),
  bold: <path d="M6 3.5h4.5a3 3 0 0 1 0 6H6v-6ZM6 9.5h5.2a3.3 3.3 0 0 1 0 6.5H6v-6.5Z" />,
  italic: <path d="M8 3.5h6M6 16.5h6M11.5 3.5 8.5 16.5" />,
  underline: <path d="M5.5 3.5v6a4.5 4.5 0 0 0 9 0v-6M4 17h12" />,
  strike: <path d="M4 10h12M6 6.2c.8-1.7 2.3-2.6 4.2-2.6 2.2 0 3.7 1.2 3.9 2.8M14 13.4c-.5 1.9-2.1 3-4.2 3-2.2 0-3.8-1.1-4.1-3" />,
  list: (
    <>
      <path d="M7.5 5h9M7.5 10h9M7.5 15h9" />
      <circle cx="4" cy="5" r="1" fill="currentColor" stroke="none" />
      <circle cx="4" cy="10" r="1" fill="currentColor" stroke="none" />
      <circle cx="4" cy="15" r="1" fill="currentColor" stroke="none" />
    </>
  ),
  ordered: (
    <>
      <path d="M8 5h8M8 10h8M8 15h8M3.4 4.2h1v2.3M3 8.7c.8-.6 1.7-.2 1.7.6 0 .9-1.7 1.8-1.7 1.8h1.8M3 14.2c.6-.4 1.7-.2 1.7.6s-1.7.8-1.7.8 1.8-.2 1.8.8-1.2 1.1-1.8.6" />
    </>
  ),
  checklist: (
    <>
      <rect x="3" y="3.8" width="4" height="4" rx="1" />
      <path d="m4 5.8 1 1 1.5-1.8M10 5.8h7" />
      <rect x="3" y="12.2" width="4" height="4" rx="1" />
      <path d="m4 14.2 1 1 1.5-1.8M10 14.2h7" />
    </>
  ),
  quote: <path d="M4 6h4v4c0 2.2-1.4 3.6-3.5 4M12 6h4v4c0 2.2-1.4 3.6-3.5 4" />,
  code: <path d="m7 6-4 4 4 4M13 6l4 4-4 4M11.5 4l-3 12" />,
  divider: <path d="M3 10h14" />,
  grid: (
    <>
      <rect x="3" y="3" width="6" height="6" rx="1" />
      <rect x="11" y="3" width="6" height="6" rx="1" />
      <rect x="3" y="11" width="6" height="6" rx="1" />
      <rect x="11" y="11" width="6" height="6" rx="1" />
    </>
  ),
  callout: (
    <>
      <rect x="3" y="4" width="14" height="12" rx="2" />
      <path d="M7 8.5v4M10 8.5v4M13 8.5v4" />
    </>
  ),
  undo: <path d="M7 5 3.5 8.5 7 12M3.5 8.5h8a4.5 4.5 0 0 1 0 9H9" />,
  redo: <path d="m13 5 3.5 3.5L13 12M16.5 8.5h-8a4.5 4.5 0 0 0 0 9H11" />,
  type: <path d="M4 5h12M10 5v11M7 16h6" />,
  palette: (
    <>
      <path d="M10 3a7 7 0 1 0 0 14c1.6 0 2-1 1.4-2-.8-1.4 0-2.6 1.8-2.6h1.2A2.6 2.6 0 0 0 17 9.8C16.6 6 13.7 3 10 3Z" />
      <circle cx="6.7" cy="8.2" r="1" fill="currentColor" stroke="none" />
      <circle cx="10" cy="6.2" r="1" fill="currentColor" stroke="none" />
      <circle cx="13.2" cy="8.2" r="1" fill="currentColor" stroke="none" />
    </>
  ),
  userPlus: (
    <>
      <circle cx="8" cy="6.8" r="2.8" />
      <path d="M2.8 16c.4-3 2.4-4.8 5.2-4.8s4.8 1.8 5.2 4.8M15.5 7v5M13 9.5h5" />
    </>
  ),
  download: <path d="M10 3v9m0 0 3.5-3.5M10 12 6.5 8.5M4 16h12" />,
  warning: (
    <>
      <path d="M10 3.2 17 16H3L10 3.2Z" />
      <path d="M10 8v3.4M10 13.6v.1" />
    </>
  ),
  drag: (
    <>
      <circle cx="7" cy="6" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="13" cy="6" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="7" cy="10" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="13" cy="10" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="7" cy="14" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="13" cy="14" r="1.1" fill="currentColor" stroke="none" />
    </>
  ),
  copy: (
    <>
      <rect x="7" y="7" width="9" height="10" rx="1.6" />
      <path d="M13 7V4.5A1.5 1.5 0 0 0 11.5 3H4.6A1.6 1.6 0 0 0 3 4.6V12a1.5 1.5 0 0 0 1.5 1.5H7" />
    </>
  ),
  external: <path d="M11 4h5v5M16 4l-7 7M14 11.5V16H4V6h4.5" />,
  target: (
    <>
      <circle cx="10" cy="10" r="7" />
      <circle cx="10" cy="10" r="3.6" />
      <circle cx="10" cy="10" r="1" fill="currentColor" stroke="none" />
    </>
  ),
  flag: <path d="M5 17V3.5h9l-2 3.5 2 3.5H5" />,
  layers: (
    <>
      <path d="m10 2.8 7 4-7 4-7-4 7-4Z" />
      <path d="m3 10 7 4 7-4M3 13.4l7 4 7-4" />
    </>
  ),
  desktop: (
    <>
      <rect x="2.8" y="3.2" width="14.4" height="9.8" rx="1.6" />
      <path d="M7 16.8h6M10 13v3.8M5 6.1h6" />
      <circle cx="14.2" cy="6.1" r=".8" />
    </>
  ),
  server: (
    <>
      <rect x="3.2" y="2.8" width="13.6" height="5.6" rx="1.4" />
      <rect x="3.2" y="11.6" width="13.6" height="5.6" rx="1.4" />
      <path d="M6.2 5.6h.1M6.2 14.4h.1M9.2 5.6h5.4M9.2 14.4h5.4" />
    </>
  ),
  network: (
    <>
      <circle cx="10" cy="4.2" r="1.8" />
      <circle cx="4.4" cy="15.2" r="1.8" />
      <circle cx="15.6" cy="15.2" r="1.8" />
      <path d="M10 6v3.6M4.4 13.4v-1.8h11.2v1.8M10 9.6v3.8" />
    </>
  ),
  cloud: (
    <path d="M6.2 15.2a3.4 3.4 0 0 1-.5-6.8 4.4 4.4 0 0 1 8.5-.6 3.3 3.3 0 0 1-.4 7.4H6.2Z" />
  ),
  panelLeft: (
    <>
      <rect x="3" y="3.5" width="14" height="13" rx="2" />
      <path d="M8 3.5v13" />
    </>
  ),
  refresh: <path d="M16 8a6.5 6.5 0 1 0-.4 5.6M16 3.5V8h-4.5" />,
  play: <path d="M6.5 4v12l9-6-9-6Z" />,
  pause: <path d="M6.5 4v12M13.5 4v12" />,
  euro: <path d="M15 5.5c-1-.9-2.2-1.4-3.6-1.4-3 0-5.2 2.6-5.2 6s2.2 6 5.2 6c1.4 0 2.6-.5 3.6-1.4M3.5 8.5h7M3.5 11.5h7" />,
  tag: (
    <>
      <path d="M3 3h6l8 8-6 6-8-8V3Z" />
      <circle cx="6.7" cy="6.7" r="1.1" />
    </>
  ),
  users: (
    <>
      <circle cx="7.5" cy="7" r="2.6" />
      <circle cx="13.6" cy="8" r="2" />
      <path d="M2.8 16c.3-2.8 2.2-4.5 4.7-4.5s4.4 1.7 4.7 4.5M12 12.2c1.9.1 3.2 1.3 3.7 3" />
    </>
  ),
  info: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M10 9v4.5M10 6.4v.1" />
    </>
  ),
  lock: (
    <>
      <rect x="4.5" y="8.5" width="11" height="8" rx="1.6" />
      <path d="M6.5 8.5V6a3.5 3.5 0 0 1 7 0v2.5" />
    </>
  ),
  bell: (
    <>
      <path d="M5 8a5 5 0 0 1 10 0c0 3.2 1 4.4 2 5.2H3c1-.8 2-2 2-5.2Z" />
      <path d="M8 16a2.2 2.2 0 0 0 4 0" />
    </>
  ),
  cut: (
    <>
      <circle cx="6" cy="6" r="2.1" />
      <circle cx="6" cy="14" r="2.1" />
      <path d="M8 7.4 16 16M8 12.6 16 4" />
    </>
  ),
  paste: (
    <>
      <rect x="5" y="4" width="10" height="13" rx="1.5" />
      <path d="M7.5 4V2.8h5V4M8 8h4M8 11h4M8 14h2.5" />
    </>
  ),
  paint: (
    <>
      <path d="M7 3.5h6v5H7zM5 8.5h10v3H5zM10 11.5v3M8.5 16.5h3" />
    </>
  ),
  alignLeft: <path d="M3 5h14M3 10h9M3 15h12" />,
  alignCenter: <path d="M3 5h14M5.5 10h9M4 15h12" />,
  alignRight: <path d="M3 5h14M8 10h9M5 15h12" />,
  alignJustify: <path d="M3 5h14M3 10h14M3 15h14" />,
  indent: <path d="M9 5h8M9 10h8M9 15h8M3 7.5 5 10l-2 2.5" />,
  outdent: <path d="M9 5h8M9 10h8M9 15h8M5.5 7.5 3.5 10l2 2.5" />,
  lineSpacing: <path d="M3 4v12M3 4l-1.5 2M3 4l1.5 2M3 16l-1.5-2M3 16l1.5-2M8 5h9M8 10h9M8 15h9" />,
  fontColor: <path d="M4 14 9 4l5 10M6.2 10.4h5.6M3 17h14" />,
  highlight: <path d="m5 12 7-8 3 3-7 8H5v-3ZM12 17h5" />,
  clearFormat: (
    <>
      <path d="M6 3h9l-1 4H5zM9.5 7 7 17M5 17h5" />
      <path d="m14 12 4 6M18 12l-4 6" />
    </>
  ),
  image: (
    <>
      <rect x="3" y="4.5" width="14" height="11" rx="1.6" />
      <circle cx="7.3" cy="8.3" r="1.2" />
      <path d="m3.5 14 4-4 3 3 2.5-2.5 3.5 3.5" />
    </>
  ),
  header: (
    <>
      <rect x="3.5" y="3.5" width="13" height="13" rx="1.3" />
      <path d="M3.5 7h13M7 10.5h6" />
    </>
  ),
  footer: (
    <>
      <rect x="3.5" y="3.5" width="13" height="13" rx="1.3" />
      <path d="M3.5 13h13M7 9.5h6" />
    </>
  ),
  pageNumber: (
    <>
      <path d="M5 2.8h6l4 4V17H5V2.8Z" />
      <path d="M11 2.8v4h4M8 10.5h1v4M8 14.5h2.5" />
    </>
  ),
  symbol: <path d="M4 16V4h4.5a3.2 3.2 0 0 1 0 6.4H4M9.5 10.4 15 16M15 4v5.2c0 2.2.8 3 2 3" />,
  toc: (
    <>
      <path d="M3 4h6M11 4h6M3 8h4.5M9 8h8M3 12h5.5M11 12h6M3 16h4M9 16h8" />
      <path d="M3 4v12" />
    </>
  ),
  footnote: (
    <>
      <path d="M4 2.8h7l4 4V17H4V2.8Z" />
      <path d="M11 2.8v4h4M6.5 10h1.2v4M6.5 14h2.8" />
    </>
  ),
  spellcheck: (
    <>
      <path d="M2.5 14 6 5l3.5 9M3.8 11h4.4M12 13.5l1.5 1.5 3-4" />
    </>
  ),
  track: (
    <>
      <path d="m4 16 .6-3 8.7-8.7 2.4 2.4L7 15.4 4 16Z" />
      <path d="m12 5.3 2.4 2.4" />
    </>
  ),
  comment: <path d="M3.5 4h13v9.5H9l-4 3v-3H3.5V4Z" />,
  read: (
    <>
      <path d="M10 5.2C8.4 4 6.2 3.6 3.5 4v11c2.7-.4 4.9 0 6.5 1.2 1.6-1.2 3.8-1.6 6.5-1.2V4c-2.7-.4-4.9 0-6.5 1.2Z" />
      <path d="M10 5.2v11" />
    </>
  ),
  web: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M3 10h14M10 3c2 2.2 3 4.5 3 7s-1 4.8-3 7c-2-2.2-3-4.5-3-7s1-4.8 3-7Z" />
    </>
  ),
  printLayout: (
    <>
      <rect x="4.5" y="2.8" width="11" height="14.4" rx="1" />
      <path d="M7 6h6M7 9h6M7 12h4" />
    </>
  ),
  zoomIn: (
    <>
      <circle cx="9" cy="9" r="5.2" />
      <path d="m13 13 4 4M9 6.5v5M6.5 9h5" />
    </>
  ),
  zoomOut: (
    <>
      <circle cx="9" cy="9" r="5.2" />
      <path d="m13 13 4 4M6.5 9h5" />
    </>
  ),
  columns: (
    <>
      <rect x="3" y="3.5" width="14" height="13" rx="1.4" />
      <path d="M10 3.5v13M3 7h14" />
    </>
  ),
  margins: (
    <>
      <rect x="5" y="3" width="10" height="14" rx="1" />
      <path d="M3 10h1.5M15.5 10H17M3 6.5v7M17 6.5v7" />
    </>
  ),
  orientation: (
    <>
      <rect x="6" y="3" width="8" height="11" rx="1" />
      <path d="M13.5 15.5h3v-3M16.5 15.5l-3-3" />
    </>
  ),
  gridlines: (
    <>
      <rect x="3" y="3.5" width="14" height="13" rx="1" />
      <path d="M3 8h14M3 12.2h14M8 3.5v13M12.5 3.5v13" />
    </>
  ),
  sum: <path d="M15 4H6l5 6-5 6h9" />,
  fx: (
    <text x="2.5" y="15.5" fontSize="13" fontStyle="italic" fontFamily="Georgia, serif" fill="currentColor" stroke="none">
      fx
    </text>
  ),
  sortAZ: (
    <>
      <path d="M3 5h6M3 10h5M3 15h4M13 4v12M10.5 13.5 13 16l2.5-2.5" />
    </>
  ),
  filterTable: (
    <>
      <path d="M3 4h14l-5.5 6.2V16L8.5 14v-3.8L3 4Z" />
    </>
  ),
  percent: (
    <>
      <path d="m6 15 8-10" />
      <circle cx="5.5" cy="6" r="1.8" />
      <circle cx="14.5" cy="14" r="1.8" />
    </>
  ),
  merge: (
    <>
      <rect x="2.5" y="6" width="6" height="8" rx="1" />
      <rect x="11.5" y="6" width="6" height="8" rx="1" />
      <path d="M8.5 10h3M8.5 8.5 7 10l1.5 1.5M11.5 8.5 13 10l-1.5 1.5" />
    </>
  ),
  freeze: (
    <>
      <rect x="3" y="3.5" width="14" height="13" rx="1" />
      <path d="M3 8h14M8 8v8.5" />
    </>
  ),
  wrap: (
    <>
      <path d="M4 5h12M4 10h8a2.5 2.5 0 0 1 0 5H9M4 15h3M9 13l-2 2 2 2" />
    </>
  ),
  caption: (
    <>
      <path d="M3 4h14M5 8h10M5 12h7M5 16h9" />
      <path d="M3 4v12" />
    </>
  ),
  bookmark: <path d="M5 3.5h10v13l-5-3.5-5 3.5v-13Z" />,
  formula: (
    <>
      <path d="M4 16c1.7 0 2.4-.8 2.7-2.6L8 5.6C8.3 3.8 9 3 10.7 3M5.2 8.5h4.6" />
      <path d="m12 9 5 6M17 9l-5 6" />
    </>
  ),
  paperclip: (
    <path d="m13.8 6.2-6.1 6.1a2.2 2.2 0 0 1-3.1-3.1l6.6-6.6a3.4 3.4 0 1 1 4.8 4.8l-6.6 6.6a4.7 4.7 0 0 1-6.6-6.6L9 1.9" />
  ),
  rss: (
    <>
      <circle cx="4.6" cy="15.4" r="1.2" fill="currentColor" stroke="none" />
      <path d="M4 10a6 6 0 0 1 6 6M4 5a11 11 0 0 1 11 11" />
    </>
  ),
  building: (
    <>
      <path d="M3.5 17V4.5A1.5 1.5 0 0 1 5 3h7a1.5 1.5 0 0 1 1.5 1.5V17M13.5 8h2A1.5 1.5 0 0 1 17 9.5V17M2.5 17h15" />
      <path d="M6 6h2M6 9h2M6 12h2M10 6h1M10 9h1M10 12h1" />
    </>
  ),
  box: (
    <>
      <path d="m10 2.8 7 3.6v7.2l-7 3.6-7-3.6V6.4l7-3.6Z" />
      <path d="m3 6.4 7 3.6 7-3.6M10 10v7.2" />
    </>
  ),
  fileEuro: (
    <>
      <path d="M4 2.8h7l4 4V17H4V2.8ZM11 2.8v4h4" />
      <path d="M11.8 12.6a2 2 0 1 0 0 2.2M8.6 12.5h3M8.6 14h2.6" />
    </>
  ),
  arrowLeft: <path d="M16.5 10h-12M9 5.5 4.5 10 9 14.5" />,
  boardAdd: (
    <>
      <rect x="3.5" y="4" width="4" height="12" rx="1" />
      <rect x="9" y="4" width="4" height="8" rx="1" />
      <path d="M15.5 5v6M12.5 8h6" />
    </>
  ),
};

export function WIcon({
  name,
  size = 18,
  className,
  strokeWidth = 1.5,
}: {
  name: string;
  size?: number;
  className?: string;
  strokeWidth?: number;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      {paths[name] ?? paths.info}
    </svg>
  );
}
