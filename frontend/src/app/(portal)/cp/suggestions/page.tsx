import { redirect } from "next/navigation";

// This list now lives in a tab of My activity. Old links still work: they open that tab (and the same item).
export default async function Page({ searchParams }: { searchParams: Promise<{ id?: string }> }) {
  const { id } = await searchParams;
  const item = id && /^\d+$/.test(id) ? `&id=${id}` : "";
  redirect(`/cp/activity?tab=suggestions${item}`);
}
