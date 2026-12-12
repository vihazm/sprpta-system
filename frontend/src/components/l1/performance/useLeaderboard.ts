"use client";

import { useCallback, useEffect, useState } from "react";
import { loadLeaderboard } from "./api";
import type { LeaderboardPage, LeaderboardQuery } from "./types";

type Shown = { key: string; data?: LeaderboardPage; error?: string };

const keyOf = (query: LeaderboardQuery, attempt: number) => JSON.stringify([query, attempt]);

// Reads one page of the leaderboard whenever the query (or a retry) changes. `loading` is derived: the page on screen
// is for a different key than the one asked for, so nothing sets state directly inside an effect.
export function useLeaderboard(query: LeaderboardQuery, initial?: { query: LeaderboardQuery; data: LeaderboardPage }) {
  const [attempt, setAttempt] = useState(0);
  const key = keyOf(query, attempt);
  const [shown, setShown] = useState<Shown>(() => (initial ? { key: keyOf(initial.query, 0), data: initial.data } : { key: "" }));

  useEffect(() => {
    if (shown.key === key) return;
    let current = true;
    void loadLeaderboard(query).then((result) => {
      if (!current) return; // a newer request has replaced this one
      setShown((prev) => ({ key, data: result.ok ? result.data : prev.data, error: result.ok ? undefined : result.message }));
    });
    return () => {
      current = false;
    };
    // `query` is covered by `key`, and `shown.key` only decides whether the first page already came with the page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  return { data: shown.data, error: shown.key === key ? (shown.error ?? null) : null, loading: shown.key !== key, reload };
}
