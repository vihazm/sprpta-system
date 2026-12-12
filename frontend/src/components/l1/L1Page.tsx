import type { ReactNode } from "react";

// The frame of every Level 1 page: a plain title row (with one optional main action), then the content.
export function L1Page({
  title,
  subtitle,
  action,
  children,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="m-0 text-[1.4rem] font-extrabold leading-tight tracking-[-0.02em] text-ink">{title}</h1>
          {subtitle && <p className="m-0 mt-0.5 text-[0.84rem] text-muted">{subtitle}</p>}
        </div>
        {action}
      </header>
      {children}
    </div>
  );
}
