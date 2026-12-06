"use client";

import type { ReactNode } from "react";

// The faint bus routes behind the menu (docs/design.md, 6.2): the path, how fast its dashes drift, and the lap
// time and start offset of the dot that travels along it.
const ROUTES = [
  { d: "M-20 470 C 80 420, 150 560, 290 500", drift: "6s", lap: "9s", begin: "0s" },
  { d: "M-20 640 C 90 700, 170 560, 290 620", drift: "9s", lap: "12s", begin: "-4s" },
  { d: "M40 940 C 60 800, 220 760, 230 600", drift: "7s", lap: "10s", begin: "-7s" },
];

/**
 * The crimson box of the Glide side panel, with the soft spotlight that follows the mouse and the moving routes.
 * The spotlight position is written straight onto the element, so a mouse move never re-renders anything.
 */
export function GlidePanel({ children }: { children: ReactNode }) {
  return (
    <aside
      onMouseMove={(e) => {
        const box = e.currentTarget.getBoundingClientRect();
        e.currentTarget.style.setProperty("--mx", `${e.clientX - box.left}px`);
        e.currentTarget.style.setProperty("--my", `${e.clientY - box.top}px`);
      }}
      className="glide-panel relative flex flex-none flex-col gap-[0.375rem] overflow-hidden rounded-[1.75rem] bg-[linear-gradient(165deg,#650720_0%,#8d0c27_50%,#b3112f_100%)] px-[0.875rem] py-[1.125rem] text-white shadow-[0_2.125rem_3.75rem_-2.25rem_rgba(110,8,30,0.8)] min-[900px]:sticky min-[900px]:top-[1.25rem] min-[900px]:h-[calc(100dvh-2.5rem)] min-[900px]:w-[16.875rem] min-[900px]:self-start"
    >
      <div aria-hidden="true" className="glide-deco pointer-events-none absolute inset-0 -z-1">
        <svg
          width="100%"
          height="100%"
          viewBox="0 0 270 920"
          preserveAspectRatio="xMidYMid slice"
          className="absolute inset-0"
        >
          {ROUTES.map((route) => (
            <path key={route.d} d={route.d} className="glide-route" style={{ animationDuration: route.drift }} />
          ))}
          {ROUTES.map((route) => (
            <circle key={route.d} r="3.5" fill="#fff" className="glide-bus">
              <animateMotion
                dur={route.lap}
                begin={route.begin}
                repeatCount="indefinite"
                calcMode="spline"
                keyTimes="0;1"
                keyPoints="0;1"
                keySplines=".45 0 .55 1"
                path={route.d}
              />
            </circle>
          ))}
        </svg>
      </div>
      {children}
    </aside>
  );
}
