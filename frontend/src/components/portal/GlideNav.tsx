"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Fragment, useState, type CSSProperties } from "react";
import { NAV_ITEMS, type Role } from "@/lib/roles";
import { NAV_ICONS } from "./nav-icons";

// The two edges of the pill move at different speeds, so it stretches towards the new item and then catches up.
const FAST = ".26s cubic-bezier(.3,.7,.2,1)";
const SLOW = ".5s cubic-bezier(.34,1.4,.5,1) .05s";

/** The menu of the Glide side panel: a white pill that glides to the clicked item. */
export function GlideNav({ role }: { role: Role }) {
  const items = NAV_ITEMS[role];
  const pathname = usePathname();
  const currentIndex = items.findIndex(
    (item) => item.href && (pathname === item.href || pathname.startsWith(`${item.href}/`)),
  );

  // The clicked item looks pressed at once, before its page has loaded. It only counts while we are still on the
  // page it was clicked from, so it lapses by itself once the new page is shown.
  const [pending, setPending] = useState<{ index: number; from: string } | null>(null);
  const onIndex = pending && pending.from === pathname ? pending.index : currentIndex;

  // Which way the pill last moved decides which edge leads.
  const [last, setLast] = useState(onIndex);
  const [down, setDown] = useState(true);
  if (onIndex !== last) {
    setDown(onIndex >= last);
    setLast(onIndex);
  }

  // A menu with group headings (Level 1) cannot use the sliding pill, which assumes evenly spaced items, so the
  // active item carries its own white background instead.
  const grouped = items.some((item) => item.group);

  return (
    <nav
      aria-label="Main"
      className={`relative flex flex-col gap-[0.375rem] max-[899px]:flex-row max-[899px]:flex-wrap${grouped ? " glide-grouped" : ""}`}
    >
      {!grouped && (
        <span
          aria-hidden="true"
          className="glide-pill"
          style={
            {
              "--i": Math.max(onIndex, 0),
              "--n": items.length,
              opacity: onIndex < 0 ? 0 : 1,
              transition: down ? `top ${SLOW}, bottom ${FAST}` : `top ${FAST}, bottom ${SLOW}`,
            } as CSSProperties
          }
        />
      )}
      {items.map((item, i) => {
        const delay = { animationDelay: `${0.08 + i * 0.07}s` };
        const heading =
          item.group && item.group !== items[i - 1]?.group ? (
            <p key={`group-${item.group}`} className="glide-group">
              {item.group}
            </p>
          ) : null;
        if (!item.href) {
          return (
            <span key={item.label} aria-disabled="true" className="glide-link glide-soon" style={delay}>
              <NavIcon d={NAV_ICONS[item.icon]} />
              <span>{item.label}</span>
              <span className="glide-tag">Soon</span>
            </span>
          );
        }
        return (
          <Fragment key={item.href}>
          {heading}
          <Link
            href={item.href}
            aria-current={i === currentIndex ? "page" : undefined}
            className={`glide-link${i === onIndex ? " glide-on" : ""}`}
            style={delay}
            onClick={(e) => {
              if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || i === currentIndex) return;
              setPending({ index: i, from: pathname });
            }}
          >
            <NavIcon d={NAV_ICONS[item.icon]} draw />
            <span>{item.label}</span>
          </Link>
          </Fragment>
        );
      })}
    </nav>
  );
}

/**
 * The menu as it looks before the address is known: the same items, none marked. The address is only known when a
 * page is requested (a case under Cases, say), so GlideNav waits in a Suspense and this is shown until then.
 */
export function GlideNavPlaceholder({ role }: { role: Role }) {
  return (
    <nav aria-label="Main" className="relative flex flex-col gap-[0.375rem] max-[899px]:flex-row max-[899px]:flex-wrap">
      {NAV_ITEMS[role].map((item) => (
        <span
          key={item.label}
          aria-disabled={item.href ? undefined : "true"}
          className={`glide-link${item.href ? "" : " glide-soon"}`}
          style={{ animation: "none" }}
        >
          <NavIcon d={NAV_ICONS[item.icon]} />
          <span>{item.label}</span>
          {item.href ? null : <span className="glide-tag">Soon</span>}
        </span>
      ))}
    </nav>
  );
}

// `draw` gives the path pathLength="1", which lets the "on" item's icon redraw itself.
function NavIcon({ d, draw }: { d: string; draw?: boolean }) {
  return (
    <svg
      className="glide-icon size-[1.1875rem]"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.9}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={d} pathLength={draw ? 1 : undefined} />
    </svg>
  );
}
