"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Icon } from "@/components/dashboard/icons";
import { api } from "@/lib/api-client";

type Alert = {
  key: string;
  kind: string;
  level: "overdue" | "soon" | "info";
  title: string;
  text: string;
  complaint_id: number;
  reference: string | null;
  since: string | null;
  read: boolean;
};
type List = { items: Alert[]; unread: number; total: number };

const BADGE = { overdue: "bg-red-600", soon: "bg-amber-500", info: "bg-slate-400" } as const;
const REFRESH_MS = 60_000;

// The bell of the Level 1 side panel: deadline alerts worked out from the complaints, unread first, with a read marker per
// alert. An alert is only a nudge; it changes nothing about the complaint.
export function NotificationCenter() {
  const [list, setList] = useState<List | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    const r = await api<List>("/api/l1/notifications");
    if (r.ok) setList(r.data);
    setFailed(!r.ok);
  }, []);
  const mark = useCallback(async (path: string, body?: unknown) => {
    const r = await api<List>(`/api/l1/notifications/${path}`, { method: "POST", body });
    if (r.ok) setList(r.data);
  }, []);

  useEffect(() => {
    // The first read happens on the next tick so it never sets state while the component is still rendering.
    const first = setTimeout(() => void load(), 0);
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!box.current?.contains(t) && !(t instanceof Element && t.closest('section[aria-label="Notifications"]'))) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const unread = list?.unread ?? 0;
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        onClick={() => {
          setOpen((o) => !o);
          void load();
        }}
        className="flex h-[2.5rem] w-full cursor-pointer items-center justify-center gap-2 rounded-[0.8125rem] border-[1.5px] border-white/35 bg-transparent px-4 text-[0.8125rem] font-bold text-white"
      >
        <Icon name="bell" size={16} />
        Notifications
        {unread > 0 && <span className="rounded-full bg-white px-2 text-[0.72rem] font-extrabold text-[#8d0c27]">{unread}</span>}
      </button>
      {open &&
        createPortal(
        <section
          aria-label="Notifications"
          className="fixed bottom-5 left-[19rem] z-50 flex max-h-[min(34rem,calc(100dvh-2.5rem))] w-[24rem] flex-col rounded-[1.25rem] bg-white p-3 text-slate-900 shadow-[0_1.5rem_3rem_-1rem_rgba(0,0,0,0.45)] max-[899px]:inset-x-3 max-[899px]:bottom-auto max-[899px]:left-3 max-[899px]:top-16 max-[899px]:w-auto"
        >
          <div className="flex items-center justify-between gap-2 pb-2">
            <b className="text-[0.9rem]">Notifications</b>
            <button
              type="button"
              disabled={unread === 0}
              onClick={() => void mark("read-all")}
              className="cursor-pointer rounded-full border border-slate-300 bg-white px-3 py-1 text-[0.72rem] font-bold disabled:cursor-default disabled:opacity-40"
            >
              Mark all as read
            </button>
          </div>
          {failed && <p className="m-0 text-[0.78rem] text-red-800" role="alert">The alerts could not be loaded just now.</p>}
          {list && list.items.length === 0 && <p className="m-0 py-3 text-[0.8rem] text-slate-600">Nothing needs your attention. No deadlines are close.</p>}
          <ul className="m-0 flex list-none flex-col gap-1.5 overflow-y-auto p-0">
            {list?.items.map((a) => (
              <li key={a.key} className={`flex gap-2 rounded-xl px-3 py-2 ${a.read ? "bg-slate-50 text-slate-600" : "bg-amber-50/60"}`}>
                <span aria-hidden="true" className={`mt-1.5 size-2.5 shrink-0 rounded-full ${BADGE[a.level]}`} />
                <span className="min-w-0 flex-1 text-[0.78rem]">
                  <b className={a.read ? "font-semibold" : ""}>{a.title}</b>
                  <span className="block">{a.text}</span>
                  <span className="mt-1 flex items-center gap-3">
                    <Link
                      href={`/l1/complaints/${a.complaint_id}`}
                      onClick={() => {
                        setOpen(false);
                        void mark("read", { keys: [a.key] });
                      }}
                      className="font-bold text-[#8d0c27]"
                    >
                      Open complaint
                    </Link>
                    {!a.read && (
                      <button type="button" onClick={() => void mark("read", { keys: [a.key] })} className="cursor-pointer border-0 bg-transparent p-0 font-semibold underline">
                        Mark as read
                      </button>
                    )}
                  </span>
                </span>
              </li>
            ))}
          </ul>
          {list && list.total > list.items.length && (
            <p className="m-0 pt-2 text-[0.72rem] text-slate-600">Showing the {list.items.length} most urgent of {list.total}.</p>
          )}
        </section>,
        document.body,
      )}
    </div>
  );
}
