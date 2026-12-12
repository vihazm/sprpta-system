"use client";

import { useEffect, useState } from "react";
import type { ApiResult } from "@/lib/api-client";

type Page<T> = { items: T[]; total: number; page: number; pageSize: number };
type Shown<T> = { key: string; data?: Page<T>; error?: string };

// One page of a list for one person, read when the person or page changes. `loading` is derived from the key.
export function usePaged<T>(load: (id: number, page: number) => Promise<ApiResult<Page<T>>>, id: number) {
  const [page, setPage] = useState(1);
  const key = `${id}:${page}`;
  const [shown, setShown] = useState<Shown<T>>({ key: "" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    void load(id, page).then((result) => {
      if (!current) return;
      setShown((prev) => ({ key, data: result.ok ? result.data : prev.data, error: result.ok ? undefined : result.message }));
    });
    return () => {
      current = false;
    };
    // `load` is a module-level function.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, page, attempt]);

  return {
    data: shown.data,
    error: shown.key === key ? (shown.error ?? null) : null,
    loading: shown.key !== key,
    page,
    setPage,
    retry: () => setAttempt((n) => n + 1),
  };
}
