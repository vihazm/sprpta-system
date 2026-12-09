import type { Metadata } from "next";
import { Suspense } from "react";
import { loadWatchlist } from "@/components/l2/api";
import { WatchlistPage } from "@/components/l2/watchlist/WatchlistPage";
import { WatchlistSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Watchlist | SPRPTA" };

// The tab and an opened bus are in the address (/l2/watchlist?kind=owners, /l2/watchlist?open=12), so the case
// page can link straight to a bus. The address is read inside Suspense.
async function Watchlist({ searchParams }: { searchParams: PageProps<"/l2/watchlist">["searchParams"] }) {
  const { kind: rawKind, open: rawOpen } = await searchParams;
  const kind = rawKind === "owners" ? "owners" : "vehicles";
  const open = typeof rawOpen === "string" && /^\d{1,15}$/.test(rawOpen) ? Number(rawOpen) : null;
  const result = await loadWatchlist(kind);
  return <WatchlistPage key={kind} data={result.ok ? result.data : undefined} open={open} />;
}

export default function Page({ searchParams }: PageProps<"/l2/watchlist">) {
  return (
    <Suspense fallback={<WatchlistSkeleton />}>
      <Reveal>
        <Watchlist searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}
