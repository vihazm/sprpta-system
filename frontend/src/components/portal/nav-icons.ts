// The icons of the Glide side panel. Each is one path on a 24 x 24 grid, so the panel
// can draw it with pathLength="1" when its link becomes the current one.

export const NAV_ICONS = {
  dashboard: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  complaints: "M5 4h14v16H5zM9 9h6M9 13h6M9 17h3",
  inbox: "M3 13l3-8h12l3 8v6H3zM3 13h5l1 3h6l1-3h5",
  newDocument: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M12 11.5v6M9 14.5h6",
  bulb: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.6.5 1 1.2 1 2V16h5.2v-.2c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z",
  bus: "M5 4h14v12H5zM5 11h14M6.5 19.5a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0M14.5 19.5a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0",
  cases: "M4 8h16v11H4zM9 8V5h6v3M4 13h16",
  chart: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  escalate: "M12 20V5M5 12l7-7 7 7",
  report: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M9 13h6M9 17h6",
  clock: "M12 7v5l3 2M12 21a9 9 0 1 0 0-18a9 9 0 0 0 0 18z",
  star: "M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z",
  scales: "M12 3v18M5 7h14M5 7l-3 7a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0zM8 21h8",
  users:
    "M9 11a3.5 3.5 0 1 0 0-7a3.5 3.5 0 0 0 0 7zM2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14.8c1.8.7 3 2.4 3.5 5.2",
  database: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  message: "M4 5h16v11H9l-5 4z",
  book: "M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2zM4 20a2 2 0 0 0 2 2h13v-4",
  sliders: "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4",
  pulse: "M3 12h4l2-5 4 10 2-5h6",
  list: "M4 6h16M4 12h16M4 18h10M17.4 18a1.6 1.6 0 1 0 3.2 0a1.6 1.6 0 1 0-3.2 0",
  flag: "M5 21V4M5 4h12l-2.5 4L17 12H5",
  search: "M11 17.5a6.5 6.5 0 1 0 0-13a6.5 6.5 0 0 0 0 13zM20 20l-4.2-4.2",
} as const;

export type NavIcon = keyof typeof NAV_ICONS;
