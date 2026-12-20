// ui-kit.js (15 Dec) — the builder's ONE design source for its 3D views: the icons, the tool buttons and their names, the fly-out beside a tool
// (its X / Y / Z fields), the gizmo's arrows and rings, and how a 3D view moves under the mouse, the trackpad and the fingers. Design (review8.js)
// and the printer's bed (machine-page.js) both take everything from here, so a change here (a rotate icon, a pan's direction) is a change in
// every view, and the interaction is the same everywhere.
// A classic script: the project page inlines it first (review_page.py, its UIKIT slot), the modules import it (/project-assets/ui-kit.js); either
// way it sets globalThis.UIKit once. Its look is the page's own CSS (.vt, .ib, .fly, .hud, .gz in review8.html).
(function () {
  'use strict';
  if (globalThis.UIKit) return;
  // ---- the icons: EVERY icon of the builder, by what it means (15 Dec: all pages take theirs from here; none draws its own) ----
  // An entry: one path (16 x 16, drawn with the current colour's stroke), several ([d, {d, w: its stroke width}]), or {svg: its markup, box: its
  // size} for circles, fills and the CAD timeline's 20 x 20 drawings. A drawing that means several things is drawn once, here, and named for
  // each meaning below: change it here and it changes on every page. Where two pages had drawn one meaning two ways, Design's drawing stayed.
  const X = 'M3.5 3.5l9 9M12.5 3.5l-9 9', LEFT = 'M10 3.5L5.5 8l4.5 4.5', RIGHT = 'M6 3.5l4.5 4.5L6 12.5', PLUS = 'M8 3v10M3 8h10';
  const LAYERS = 'm2 5 6-3 6 3-6 3z M2 8l6 3 6-3 M2 11l6 3 6-3', PENCIL = 'M3 13l1-3.6 7.4-7.4 2.6 2.6L6.6 12zM9.8 3.6l2.6 2.6';
  const CUBE = 'M8 1.8l5.6 3.1v6.2L8 14.2l-5.6-3.1V4.9zM2.4 4.9L8 8l5.6-3.1M8 8v6.2', CHECK = 'M3 8.5l3.2 3.2L13 4.8', PULSE = 'M1.5 8.5h3l2-5 3 9 2-4h3';
  const SPIN = 'M13.2 8.6A5.3 5.3 0 1 1 11.6 4M12 1.6v2.8H9.2', CW = 'M12.5 8a4.5 4.5 0 1 1-1.3-3.2M11.2 1.8v2.5H8.7', RESET = 'M3.4 6.6A5 5 0 1 1 3 9.6M3.4 2.6v4h4';
  const TRASH = 'M2.5 4.2h11M6.2 4.2V2.6h3.6v1.6M3.8 4.2l.7 9.3h7l.7-9.3M6.6 6.8v4.6M9.4 6.8v4.6', STOP = 'M4 4h8v8H4z';
  const RULER = 'M1.8 10.6l8.8-8.8 3.6 3.6-8.8 8.8zM4.6 7.8l1.6 1.6M6.6 5.8l1 1M8.6 3.8l1.6 1.6', FILE = 'M3 1.8h7l3 3v9.4H3zM10 2v3h3';
  const CAMERA = 'M2 5h2.6l1.2-1.8h4.4L11.4 5H14v8H2z M10.4 9a2.4 2.4 0 1 1-4.8 0 2.4 2.4 0 0 1 4.8 0z', CHAT = 'M2 3h12v8H6.5L3.5 13.8V11H2z';
  const PRINTER = 'M4.5 6V1.8h7V6M4.5 11.5H2.5V6h11v5.5h-2M4.5 9.5h7v4.7h-7z', PRINT3D = 'M5.5 2.5h5v3h-5zM6.8 5.5L8 7.3l1.2-1.8M2.5 13.5h11M4.5 11.3h7M6 9.3h4';
  const EYE = '<path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8 12.1 12.5 8 12.5 1.5 8 1.5 8z"/><circle cx="8" cy="8" r="2"/>';
  const TRANSPARENT = '<path stroke-dasharray="2 1.6" d="M2 5.5h8.5V14H2z"/><path d="M5.5 2H14v8.5h-3.5M5.5 5.5V2"/>';
  const ICONS = {
    // the 3D tools (Design's column, the printer's bed)
    select: 'M4 2.2v10.6l2.9-2.7 1.9 4.3 1.9-.8-1.9-4.2h4z',
    move: 'M8 1.5v13M1.5 8h13M6 3.5l2-2 2 2M6 12.5l2 2 2-2M3.5 6l-2 2 2 2M12.5 6l2 2-2 2',
    rotate: SPIN, scale: 'M2.5 13.5h6v-6h-6zM8.5 7.5l5-5M9.5 2.5h4v4', measure: RULER,
    section: ['M2 5.5h8.5V14H2zM2 5.5L5.5 2H14v8.5L10.5 14M10.5 5.5L14 2', { d: 'M6.2 1.2v14', w: 2 }],
    markup: PENCIL, eraser: 'M6.2 13.5h7.3M2.8 10.1l6-6a1.4 1.4 0 0 1 2 0l2.1 2.1a1.4 1.4 0 0 1 0 2l-5.3 5.3H5.9l-3.1-3.1a.7.7 0 0 1 0-1zM5.6 7.3l4.1 4.1',
    screen: 'M2 3h12v9H2zM6 14.5h4', model: CUBE, flip: 'M8 1.8v12.4M4.6 5.2L8 1.8l3.4 3.4M4.6 10.8L8 14.2l3.4-3.4', cw: CW,
    ccw: 'M3.5 8a4.5 4.5 0 1 0 1.3-3.2M4.8 1.8v2.5h2.5',
    // actions
    add: PLUS, edit: PENCIL, close: X, clear: X, remove: X, no: X, delete: TRASH, clearAll: TRASH,
    reset: RESET, natural: RESET, resetAll: 'M3.4 6.6A5 5 0 1 1 3 9.6M3.4 2.6v4h4M8 6v4M6 8h4', again: 'M12.5 6A4.5 4.5 0 1 0 13 9.5M12.5 2.8V6H9.3',
    undo: 'M5.5 3.2L2.5 6.2l3 3M2.5 6.2h7a4 4 0 0 1 0 8H6.5', redo: 'M10.5 3.2l3 3-3 3M13.5 6.2h-7a4 4 0 0 0 0 8h3',
    send: 'M1.8 7.8l12.4-5.6-4.4 12-2.3-4.6zM7.5 9.6l6.7-7.4', forward: 'M3.2 8h9.6m-4-4 4 4-4 4',
    back: LEFT, prev: LEFT, next: RIGHT, up: 'M3.5 10l4.5-4.5 4.5 4.5', expand: 'M4.5 3.5L8 7l3.5-3.5M4.5 9L8 12.5 11.5 9',
    open: 'M9 2.5h4.5V7 M13.5 2.5 7.5 8.5 M12 9.5v4H2.5V4h4', download: 'M8 2.5v8M4.5 7L8 10.5 11.5 7M3 13.5h10', upload: 'M8 12.5V3.5M4.5 7 8 3.5 11.5 7M3 13.5h10',
    fit: 'M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4', zoomIn: PLUS, zoomOut: 'M3 8h10', home: 'M2 7.5L8 2.5l6 5 M4 6.5v7h3v-4h2v4h3v-7', projection: CUBE,
    dockTop: 'M2.5 2.5h11v11h-11zM2.5 6.5h11M4.5 4.5h7', dockBottom: 'M2.5 2.5h11v11h-11zM2.5 9.5h11M4.5 11.5h7',
    print: PRINTER, slice: LAYERS, pause: 'M5.5 3.5v9M10.5 3.5v9', play: 'M5 3.5l7.5 4.5L5 12.5z', stop: STOP, interrupt: STOP,
    power: 'M8 1.8v6M4.6 4.2a5 5 0 1 0 6.8 0', connect: 'M6 10l4-4M5.2 8.2l-1.4 1.4a2 2 0 0 0 2.8 2.8l1.4-1.4M10.8 7.8l1.4-1.4a2 2 0 0 0-2.8-2.8L8 5',
    test: PULSE, options: 'M2.5 4.5h11M2.5 11.5h11M5.5 3v3M10.5 10v3', checkAll: 'm1.5 8.5 2.8 2.8L9.5 6M6.5 11.3 12 5.8M9.3 11.3l5.2-5.5',
    // the app: settings, light and dark, its places
    settings: { svg: '<path d="M6.9 1.5h2.2l.35 1.75 1.3.55 1.5-1 1.55 1.55-1 1.5.55 1.3 1.75.35v2.2l-1.75.35-.55 1.3 1 1.5-1.55 1.55-1.5-1-1.3.55-.35 1.75H6.9l-.35-1.75-1.3-.55-1.5 1-1.55-1.55 1-1.5-.55-1.3-1.75-.35V6.9l1.75-.35.55-1.3-1-1.5 1.55-1.55 1.5 1 1.3-.55z"/><circle cx="8" cy="8" r="2.1"/>' },
    theme: { svg: '<circle cx="8" cy="8" r="5.6"/><path d="M8 2.4a5.6 5.6 0 0 1 0 11.2z" fill="currentColor"/>' },
    light: 'M8 1.5v1.8M8 12.7v1.8M1.5 8h1.8M12.7 8h1.8M3.4 3.4l1.3 1.3M11.3 11.3l1.3 1.3M3.4 12.6l1.3-1.3M11.3 4.7l1.3-1.3M8 5a3 3 0 1 0 .01 0z',
    dark: 'M12.8 10.2A5.6 5.6 0 0 1 5.8 3.2a5.6 5.6 0 1 0 7 7z',
    design: CUBE, analysis: 'M2.5 11.5a5.5 5.5 0 0 1 11 0M8 11.5l3-4M2 13.5h12', manufacturing: 'M1.5 13.5h13M2.5 13.5V7.5L6 4.5v3l3.5-3v3L13 4.5v9M7 13.5v-3h2v3',
    assembly: LAYERS, brief: 'M3 1.8h7l3 3v9.4H3zM10 2v3h3M5.2 7.3h5.5M5.2 9.5h5.5M5.2 11.6h3.8', folder: 'M1.6 4h4.8l1.6 1.6h6.4v8H1.6z',
    archive: 'M2 2.8h12v3.2H2z M2.8 6v7.2h10.4V6 M6.4 8.8h3.2',
    // what the 3D view shows
    display: LAYERS, filter: { svg: '<path d="M2 3.5h12M2 8h12M2 12.5h12"/><circle cx="10.5" cy="3.5" r="1.7"/><circle cx="5" cy="8" r="1.7"/><circle cx="11" cy="12.5" r="1.7"/>' },
    shaded: { svg: '<circle cx="8" cy="8" r="6" fill="currentColor" fill-opacity=".28"/><path d="M8 2a6 6 0 1 0 6 6 4.6 4.6 0 0 1-6-6z" fill="currentColor"/>' },
    lines: { svg: '<circle cx="8" cy="8" r="6"/><ellipse cx="8" cy="8" rx="2.6" ry="6"/><path d="M2 8h12"/>' },
    xray: { svg: '<path stroke-dasharray="1.6 1.4" d="M2 2h12v12H2z"/><rect x="5" y="5" width="6" height="6" fill="currentColor"/>' },
    transparent: { svg: TRANSPARENT }, stress: { svg: '<circle cx="8" cy="8" r="6" fill="url(#rampg)" stroke="none"/>' },
    markers: { svg: '<circle cx="8" cy="8" r="5.5"/><circle cx="8" cy="8" r="1.6" fill="currentColor"/>' },
    isolate: { svg: '<path d="M8 1v3.2M8 11.8V15M1 8h3.2M11.8 8H15"/><rect x="5.6" y="5.6" width="4.8" height="4.8" fill="currentColor"/>' },
    eye: { svg: EYE }, 'eye-off': { svg: EYE + '<path d="M2.5 13.5l11-11"/>' }, hide: { svg: EYE + '<path d="M2.5 13.5l11-11"/>' },
    'eye-mixed': { svg: EYE + '<path d="M8 8l5.5-5.5" stroke-dasharray="1.6 1.4"/>' },
    'eye-cut': { svg: EYE + '<path class="cut" d="M2.5 13.5l11-11"/>' },          // (the board report's: its cut shows while pressed)
    // the chat, pictures, files
    chat: CHAT, dictate: 'M8 1.8a2 2 0 0 1 2 2v4a2 2 0 0 1-4 0v-4a2 2 0 0 1 2-2zM4.5 7.5a3.5 3.5 0 0 0 7 0M8 11v3M5.8 14h4.4',
    camera: CAMERA, video: 'M2 4.5h8.5v7H2z M10.5 7l3.5-2v6l-3.5-2', film: 'M1.6 2.4h12.8v11.2H1.6z M4 2.4v11.2m8-11.2v11.2 M1.6 5.6H4m-2.4 4.8H4m8-4.8h2.4m-2.4 4.8h2.4',
    images: 'M4 4.2V1.8h10.2V10H12 M1.8 4.2H12v10H1.8z M2.6 12.6l3.2-3.2 2.4 2.4 1.4-1.4 2.2 2.2',
    attach: 'm5 9 5-5a1.7 1.7 0 0 1 2.4 2.4l-6.1 6.1A3 3 0 0 1 2 8.3l7-7', phone: 'M5 1.5h6v13H5z M7 12.5h2', file: FILE,
    drawing: FILE + 'M5 10.5l2-3 3 4H5z', chart: 'M2 12h12 M4 10V6h3v4 M10 10V3h3v7',
    form: 'M2 3h12v10H2zM2 6h12M4.5 8.5h4M4.5 10.5h7', person: 'M8 8a2.6 2.6 0 1 0 0-5.2A2.6 2.6 0 0 0 8 8zM3 14c.6-2.8 2.6-4.3 5-4.3s4.4 1.5 5 4.3',
    pin: 'M8 14s4.5-4.6 4.5-8A4.5 4.5 0 0 0 3.5 6c0 3.4 4.5 8 4.5 8zM8 4.6a1.4 1.4 0 1 0 .01 0z',
    question: 'M5.5 5.8a2.5 2.5 0 1 1 3.6 2.3c-.7.3-1.1.9-1.1 1.6v.6M8 12.4v.3', answer: 'M3 13 8 3l5 10M5 9h6',
    clock: 'M8 2a6 6 0 1 0 .01 0zM8 4.5V8l2.4 1.6', history: 'M8 14.5a6.5 6.5 0 1 0-6.2-4.6M1.5 13.5l.3-3.6 3.4 1.1M8 4.5V8l2.5 1.6',
    // states and the work's activity
    check: CHECK, done: CHECK, warn: 'M8 2 15 14H1zM8 6.2v3.6M8 11.6v.4', need: 'M8 1.5a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13z M8 4.6v4.4 M8 11v.6',
    issue: 'M3.5 14.5V2M3.5 2.5h8.5l-1.6 3.2 1.6 3.3H3.5', new: 'M8 1.8l1.8 4 4.4.5-3.3 3 .9 4.3L8 11.4l-3.8 2.2.9-4.3-3.3-3 4.4-.5z',
    work: PULSE, changes: CUBE, decision: 'M8 1.5 14.5 8 8 14.5 1.5 8zM5.4 8.1l1.9 1.9 3.4-3.6', stack: LAYERS, task: { svg: '<circle cx="8" cy="8" r="5.5"/>' },
    // the workshop: its methods, buying
    list: 'M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.6M2.5 8h.6M2.5 12h.6', printing: PRINT3D, laser: 'M8 1.5v7.2M2.5 11.2L8 9l5.5 2.2L8 13.6zM5.2 7.4L3.8 6.3M10.8 7.4l1.4-1.1',
    bend: 'M2.5 13h6.2L13 5.4M2.5 10.8h5L11.1 4.3', cnc: 'M6.5 1.5h3v3.5h-3zM7 5v5.2l1 1.8 1-1.8V5M7 7.4l2-.9M7 9.4l2-.9M2.5 14.5h11',
    pcb: 'M2.5 2.5h11v11h-11zM6 6h4v4H6zM8 2.5V6M8 10v3.5M2.5 8H6M10 8h3.5', own: 'M2.5 13.5l6-6M9.6 2.6a3.4 3.4 0 0 1 3.8 3.8l-1.9-.4-1.6-1.6z',
    tag: 'M2.5 8.5l6-6h5v5l-6 6zM10.6 5.4h.01', cart: 'M1.5 2.5h2l1.8 8h7.2l1.5-5.5H4.2M6.5 13.5h.01M11.5 13.5h.01',
    // the board's motions and the assembly's tools
    shift: 'M2 8h12M5 5L2 8l3 3M11 5l3 3-3 3', fold: 'M2.5 12.5h5.5l5.5-7M8 12.5v-1', stand: 'M3 13.5h10M8 13.5V5M5 7.5L8 4.5l3 3',
    steer: 'M8 2a6 6 0 1 0 .1 0zM8 6v-4M2.4 9.6L6 8.2M13.6 9.6L10 8.2', spin: SPIN,
    hex: 'M4 3v10h6', spanner: 'M9.5 3.5a3 3 0 1 0 3 3l-6.5 6.5', torque: CW, screwdriver: 'M9 3.5l3.5 3.5-2 2L7 5.5zM8.2 7.8L2.5 13.5',
    drop: 'M8 2.5C6.5 5 4.5 7.3 4.5 9.6a3.5 3.5 0 0 0 7 0C11.5 7.3 9.5 5 8 2.5z',
    // (19 Dec) slicing: the printer page's Filament, Detail and Strength, More settings' groups, a print's estimates
    spool: { svg: '<circle cx="7" cy="9" r="5"/><circle cx="7" cy="9" r="1.6"/><path d="M7 4h7"/>' },
    detail: 'M1.5 13.5h13M2.5 11h11M3.8 8.5h8.4M5.5 6h5M7 3.5h2', strength: 'M4 8h8M4 4.5v7M12 4.5v7M2 6v4M14 6v4',
    walls: 'M2 2h12v12H2zM4.6 4.6h6.8v6.8H4.6z',
    topSkin: { svg: '<path d="M2.5 2.5h11v11h-11z"/><path d="M2.5 2.5h11v3.6h-11z" fill="currentColor"/>' },
    infill: 'M2.5 2.5h11v11h-11zM2.5 8 8 2.5M2.5 13.5l11-11M8 13.5 13.5 8M8 2.5l5.5 5.5M2.5 2.5l11 11M2.5 8 8 13.5',
    nozzle: 'M4.5 2h7v4.5h-7zM5.8 6.5h4.4L9 9.8H7zM8 9.8v1.4M4 14h8', speed: 'M3 3.5l4.5 4.5L3 12.5M8.5 3.5 13 8l-4.5 4.5',
    retract: 'M5.6 9.5h4.8L9 12.5H7zM8 7.5V2M6 4l2-2 2 2',
    fan: { svg: '<circle cx="8" cy="8" r="6"/><path d="M8 8c0-2.5 1.5-4 3.5-4M8 8c2.2 1.2 2.8 3.3 1.8 5M8 8c-2.2 1.3-4.3.9-5.3-.8"/>' },
    supports: 'M1.5 13.5h13M2.5 13.5V3h11v3.5H5.5v7M8 8.5v3.5M10.5 8.5v3.5M13 8.5v3.5', adhesion: 'M1.5 13.5h13M2.5 11.5h11M5.5 11.5V4h5v7.5',
    vase: 'M5.5 2h5M6.2 2c0 2.4-2.7 3.2-2.7 6.6 0 3 1.8 5.4 4.5 5.4s4.5-2.4 4.5-5.4c0-3.4-2.7-4.2-2.7-6.6',
    lock:'M4.5 7.5h7v6h-7zM5.8 7.5V5.3a2.2 2.2 0 0 1 4.4 0v2.2',
    search: 'M7 2.5a4.5 4.5 0 1 0 .01 0zM10.3 10.3l3.7 3.7',
    // the wiring diagram's parts (14 x 12, at a part's top right: wiring.js takes their paths)
    'wire-source': 'M2 3v6M5 1v10M8 3v6M11 1v10', 'wire-fuse': 'M2 4h10v4H2zM0 6h14', 'wire-switch': 'M0 9h4l7-5M11 9h3M4 9h.1',
    'wire-controller': 'M1 2h12v8H1zM3.5 7l2-2.5 2 2.5 2-2.5', 'wire-connector': 'M1 3h5v6H1zM8 4h5M8 8h5', 'wire-port': 'M7 1a5 5 0 1 0 .1 0zM7 5.9h.1',
    'wire-display': 'M1 2h12v8H1zM3 6h8', 'wire-button': 'M7 2a4 4 0 1 0 .1 0z', 'wire-receiver': 'M7 11V4M3 1.5l4 2.5 4-2.5',
    'wire-converter': 'M1 2h12v8H1zM3 5h3M3 7.5h3M8.5 5l2.5 2.5M11 5l-2.5 2.5', 'wire-passthrough': 'M5 0v12M9 0v12M0 6h14', 'wire-motor': 'M7 1a5 5 0 1 0 .1 0zM4 8V4l3 3 3-3v4',
    // the CAD timeline's features (20 x 20)
    timeline: { svg: '<path d="M2 14h16M4 6h4v5H4zm8-3h4v8h-4z"/>', box: 20 }, end: { svg: '<path d="m5 5 7 5-7 5zm10 0v10"/>', box: 20 },
    'feature-block': { svg: '<path d="m3 6 7-4 7 4v8l-7 4-7-4zm0 0 7 4 7-4m-7 4v8"/>', box: 20 }, 'feature-script': { svg: '<path d="m7 6-4 4 4 4 m6-8 4 4-4 4 M11 4 9 16"/>', box: 20 },
    'feature-start': { svg: '<path d="M4 5v10m3-5h10"/>', box: 20 }, 'feature-cylinder': { svg: '<path d="M3 5a7 3 0 1 0 14 0 7 3 0 1 0-14 0m0 0v9a7 3 0 0 0 14 0V5"/>', box: 20 },
    'feature-profile': { svg: '<path d="M3 4h13v5h-5v7H3z"/>', box: 20 }, 'feature-hole': { svg: '<path d="M2 5h16v10H2z M13 10a3 3 0 1 0-6 0 3 3 0 1 0 6 0"/>', box: 20 },
    'feature-pad': { svg: '<path d="M2 15h16v3H2z M5 15V8l3-3h6v10"/>', box: 20 }, 'feature-boss': { svg: '<path d="M2 14h4V8h8v6h4v3H2z"/>', box: 20 },
    'feature-counterbore': { svg: '<path d="M2 5h4v5h2v6h4v-6h2V5h4"/>', box: 20 }, 'feature-countersink': { svg: '<path d="M2 5h16m-14 0 4 5v6h4v-6l4-5"/>', box: 20 },
    'feature-chamfer': { svg: '<path d="M3 16V4h7l7 7v5z M10 4l7 7"/>', box: 20 }, 'feature-fillet': { svg: '<path d="M3 16V4h5a9 9 0 0 1 9 9v3z"/>', box: 20 },
    'feature-revision': { svg: '<path d="M6 3v14m6-12v3c0 3-6 2-6 6m2-10a2 2 0 1 0-4 0 2 2 0 1 0 4 0"/>', box: 20 },
    'feature-pocket': { svg: '<path d="M2 5h16v11H2z M6 5v5h8V5"/>', box: 20 }, 'feature-revolve': { svg: '<path d="M10 3v14 M6 6a6 3 0 1 0 8 0 M4 12h3v4H4z"/>', box: 20 },
    'feature-sweep': { svg: '<path d="M3 17c0-8 4-12 14-12 M3 13c0-6 4-10 14-10"/>', box: 20 }, 'feature-shell': { svg: '<path d="M3 4h14v12H3z M6 4v9h8V4"/>', box: 20 },
    'feature-linear_pattern': { svg: '<path d="M3 8h3v4H3zm5 0h3v4H8zm5 0h3v4h-3z"/>', box: 20 },
    'feature-circular_pattern': { svg: '<path d="M10 3a2 2 0 1 0 0 .1 M16 10a2 2 0 1 0 0 .1 M10 17a2 2 0 1 0 0 .1 M4 10a2 2 0 1 0 0 .1"/>', box: 20 },
    'feature-mirror': { svg: '<path d="M10 2v16 M3 6l4 4-4 4z M17 6l-4 4 4 4z"/>', box: 20 }, 'feature-combine': { svg: '<path d="M3 6h9v9H3z M8 3h9v9H8"/>', box: 20 },
  };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const part = p => typeof p === 'string' ? '<path d="' + p + '"/>' : '<path d="' + p.d + '"' + (p.w ? ' stroke-width="' + p.w + '"' : '') + '/>';
  // an icon's drawing: the markup inside its <svg>; its box ("0 0 16 16"); its path data, for a drawing of paths ('' for one with circles)
  const inner = name => { const v = ICONS[name]; return !v ? '' : v.svg != null ? v.svg : (Array.isArray(v) ? v : [v]).map(part).join(''); };
  const box = name => { const s = (ICONS[name] && ICONS[name].box) || 16; return '0 0 ' + s + ' ' + s; };
  const d = name => { const v = ICONS[name]; return !v || v.svg != null ? '' : (Array.isArray(v) ? v : [v]).map(p => typeof p === 'string' ? p : p.d).join(' '); };
  // the icon: <svg viewBox="0 0 16 16" aria-hidden="true" data-icon="name" …attrs><path d=…/></svg> (data-icon: which icon it is, for a
  // check or a reader); attrs: the svg tag's own ({class: 'q-i'}); an unknown name draws nothing rather than a wrong icon
  function icon(name, attrs) {
    if (!ICONS[name]) return '';
    let a = '';
    for (const k in attrs || {}) if (attrs[k] != null && attrs[k] !== false) a += ' ' + k + '="' + esc(attrs[k]) + '"';
    return '<svg viewBox="' + box(name) + '" aria-hidden="true" data-icon="' + esc(name) + '"' + a + '>' + inner(name) + '</svg>';
  }
  // the same as an element, for code that builds the page with nodes (an unknown name: an empty svg, so the layout holds)
  function element(name, attrs) {
    const t = document.createElement('template');
    t.innerHTML = icon(name, attrs) || '<svg viewBox="0 0 16 16" aria-hidden="true"></svg>';
    return t.content.firstChild;
  }
  // the pages' own HTML: <svg data-icon="name"> drawn here (its class, its aria-* and the rest stay); called at load, and again by a page
  // that adds such markup later
  function fill(root) {
    (root || document).querySelectorAll('svg[data-icon]').forEach(s => {
      const name = s.getAttribute('data-icon');
      s.setAttribute('viewBox', box(name));
      if (!s.hasAttribute('aria-label') && !s.hasAttribute('role')) s.setAttribute('aria-hidden', 'true');
      s.innerHTML = inner(name);
    });
  }
  // ---- the tools: their names and keys (Design: review8.js SHORTCUT_KEYS), one button each, pressed while it is the tool in use ----
  const TOOLS = { select: ['Select', 'V'], move: ['Move', 'G'], rotate: ['Rotate', 'R'], scale: ['Scale', ''], measure: ['Measure', 'M'],
    section: ['Section', 'S'], markup: ['Markup', 'P'] };
  // a tool's button: data-tool for a tool, an id for a toggle (Design's Section and Markup); title "Move · G" (its key, when it has one)
  function toolButton(t, pressed = false) {
    const spec = typeof t === 'string' ? { tool: t } : t, key = spec.tool || spec.icon, [name, k] = TOOLS[key] || [key, ''];
    return '<button class="ib" type="button"' + (spec.tool ? ' data-tool="' + esc(spec.tool) + '"' : '') + (spec.id ? ' id="' + esc(spec.id) + '"' : '') +
      ' title="' + esc(name + (k ? ' · ' + k : '')) + '" aria-label="' + esc(name) + '" aria-pressed="' + (pressed ? 'true' : 'false') + '">' + icon(spec.icon || spec.tool) + '</button>';
  }
  // a column of tools: the first one pressed (Select)
  const toolColumn = list => list.map((t, i) => toolButton(t, i === 0)).join('');
  // a fly-out's action button (Reset, Send, Clear…): data-a, its icon, its name (and what a screen reader says, when longer)
  const flyButton = (a, name, ic = a, said = name) => '<button class="ib" type="button" data-a="' + esc(a) + '" title="' + esc(name) + '" aria-label="' + esc(said) + '">' + icon(ic) + '</button>';
  // ---- the axes: X red, Y green, Z blue, in every view, field and gizmo ----
  const AXES = { color: ['#e0322b', '#22a04b', '#2f6fe0'], label: ['X', 'Y', 'Z'] };
  // one axis' field in a fly-out: its letter in its colour, its number (data-f: which axis; step; title: its unit)
  const axisField = (i, { id, f = i, step = '1', title = '', value = '', label = AXES.label[i], color = AXES.color[i] } = {}) =>
    '<span class="fr"><label for="' + esc(id) + '" style="color:' + color + '">' + esc(label) + '</label><input id="' + esc(id) + '" data-f="' + esc(f) +
    '" type="number" step="' + esc(step) + '" title="' + esc(title) + '"' + (value !== '' ? ' value="' + esc(value) + '"' : '') + '></span>';
  // ---- the gizmo, drawn over the view in its SVG (.gz): an arrow to grab (k: what it moves, i: its axis), a ring ----
  const f1 = v => v.toFixed(1), pts = L => L.map(q => f1(q[0]) + ',' + f1(q[1])).join(' ');
  function arrow(s, t, col, k, i) {
    const dx = t[0] - s[0], dy = t[1] - s[1], l = Math.hypot(dx, dy);
    if (l < 12) return '';
    const ux = dx / l, uy = dy / l, b = [t[0] - ux * 11, t[1] - uy * 11];
    return '<g style="color:' + col + '"><line x1="' + f1(s[0] + ux * 6) + '" y1="' + f1(s[1] + uy * 6) + '" x2="' + f1(b[0]) + '" y2="' + f1(b[1]) + '" stroke="currentColor" stroke-width="2.2"/>' +
      '<polygon points="' + pts([t, [b[0] - uy * 5, b[1] + ux * 5], [b[0] + uy * 5, b[1] - ux * 5]]) + '" fill="currentColor"/>' +
      (k ? '<line class="h" data-g="' + k + '" data-i="' + i + '" x1="' + f1(s[0] + ux * 14) + '" y1="' + f1(s[1] + uy * 14) + '" x2="' + f1(t[0]) + '" y2="' + f1(t[1]) + '" stroke="transparent" stroke-width="16"/>' : '') + '</g>';
  }
  // a ring round an axis: its screen points (73 of them round the centre), grabbed by a wide clear line over it
  const ring = (P, col, i, k = 'r') => '<g style="color:' + col + '"><polyline points="' + pts(P) + '" fill="none" stroke="currentColor" stroke-width="2"/>' +
    '<polyline class="h" data-g="' + k + '" data-i="' + i + '" points="' + pts(P) + '" fill="none" stroke="transparent" stroke-width="14"/></g>';
  const dot = s => '<circle class="dot" cx="' + f1(s[0]) + '" cy="' + f1(s[1]) + '" r="3.5"/>';
  const GIZMO_PX = 84;          // (an arrow's length on screen; a ring's radius is 0.8 of it)
  // ---- moving a 3D view: the same in every view (Design's, then the bed's took it, 15 Dec) ----
  // a drag with the main button turns the view round its target; with the right button (a two-finger click on a trackpad, Ctrl-click on a Mac),
  // the middle button or Shift, it moves the view in the screen's plane, the model following the pointer; two fingers pinch to zoom and move it;
  // the wheel (a two-finger scroll) zooms; under 5 px a press is a click
  const isMac = /mac|iphone|ipad/i.test(navigator.userAgentData?.platform || navigator.platform || '');
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const nrm = a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
  const nav = {
    TURN: 0.008, PITCH: 1.553, ZOOM: 0.0011, CLICK: 5, isMac,
    secondary: e => e.button === 2 || (isMac && e.ctrlKey && e.button === 0),
    pans: e => nav.secondary(e) || e.button === 1 || e.shiftKey,
    orbit(cam, dx, dy) { cam.yaw += dx * nav.TURN; cam.pitch = Math.max(-nav.PITCH, Math.min(nav.PITCH, cam.pitch + dy * nav.TURN)); },
    // the target moved so the model follows the pointer: (right, up) the camera's axes in the view's world, wpp its world size of a pixel
    pan(cam, dx, dy, right, up, wpp) { for (let d = 0; d < 3; d++) cam.target[d] += (-dx * right[d] + dy * up[d]) * wpp; },
    zoom: (dist, deltaY) => dist * Math.exp(deltaY * nav.ZOOM),
    // the camera's right, up, towards-the-eye and up-hint vectors: yaw and pitch in a Y-up frame, then into the view's world (toWorld)
    axes(yaw, pitch, toWorld = v => v) {
      const cp = Math.cos(pitch), sg = pitch > 0 ? 1 : -1, dir = [cp * Math.cos(yaw), Math.sin(pitch), cp * Math.sin(yaw)];
      const up = Math.abs(pitch) > 1.56 ? [-Math.cos(yaw) * sg, 0, -Math.sin(yaw) * sg] : [0, 1, 0], x = nrm(cross(up, dir));
      return [x, cross(dir, x), dir, up].map(toWorld);
    },
    zUp: v => [v[0], -v[2], v[1]],          // (a Z-up world: the board's, the printer's bed)
    // two fingers: the zoom from their spread, the move of their middle
    pinch(prev, a, b) { const d = Math.hypot(a.x - b.x, a.y - b.y), m = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; return { d, m, k: prev && d > 0 && prev.d > 0 ? prev.d / d : 1, dx: prev ? m.x - prev.m.x : 0, dy: prev ? m.y - prev.m.y : 0 }; },
    vec: { sub, dot: dot3, cross, nrm },
  };
  // (15 Dec, the print time on the printer) a time span as every page says it (45 min, 1 h 05 min) and a moment as a
  // clock time (today 21:43, another day with its weekday)
  const duration = sec => { const m = Math.max(1, Math.round(sec / 60)); return m >= 60 ? Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0') + ' min' : m + ' min'; };
  const clock = at => { const t = new Date(at * 1000), hm = String(t.getHours()).padStart(2, '0') + ':' + String(t.getMinutes()).padStart(2, '0');
    return t.toDateString() === new Date().toDateString() ? hm : t.toLocaleDateString('en-GB', { weekday: 'short' }) + ' ' + hm; };
  // a running print's times, as the printer page and Manufacturing's printing card say them: "1 h 04 min left · ends 21:43 · layer 20 / 305"
  // (the printer's status: workshop.py status, left and endsAt; a paused print has no end)
  const printTimes = st => [st?.left != null ? duration(st.left) + ' left' : '', st?.endsAt ? 'ends ' + clock(st.endsAt) : '',
    st?.layer && st?.layers ? 'layer ' + st.layer + ' / ' + st.layers : ''].filter(Boolean).join(' · ');
  globalThis.UIKit = Object.freeze({ ICONS: Object.freeze(ICONS), icon, inner, box, d, element, fill, TOOLS, toolButton, toolColumn, flyButton, AXES,
    axisField, arrow, ring, dot, GIZMO_PX, nav, esc, duration, clock, printTimes });
  if (typeof document === 'undefined') return;
  // Design's tool column (review8.html: #vt, data-kit=tools) filled here, before the page's script finds its buttons; then every
  // <svg data-icon> the page has so far, and the rest once it is all read
  const vt = document.getElementById('vt');
  if (vt && vt.dataset.kit === 'tools' && !vt.children.length)
    vt.innerHTML = toolColumn(['select', 'move', 'rotate', 'measure', { id: 'secb', icon: 'section' }, { id: 'pen', icon: 'markup' }]);
  fill();
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => fill());
})();
