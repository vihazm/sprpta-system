import { api } from "@/lib/api-client";

export type DirectoryKind = "driver" | "conductor";
export type DirectoryEntry = { id: number; name: string; phone: string | null };
export type DirectoryPage = { items: DirectoryEntry[]; total: number; page: number; pageSize: number };

// The read-only driver and conductor directory. Nothing here can add, change or remove a record.
export async function loadDirectory(kind: DirectoryKind, search: string, page: number) {
  const params = new URLSearchParams({ person_type: kind, page: String(page) });
  if (search.trim()) params.set("search", search.trim());
  const result = await api<{
    items: { id: number; full_name: string; phone: string | null }[];
    total: number;
    page: number;
    page_size: number;
  }>(`/api/l1/complaints/lookup/directory?${params}`);
  if (!result.ok) return result;
  const b = result.data;
  return {
    ok: true as const,
    data: {
      items: b.items.map((p) => ({ id: p.id, name: p.full_name, phone: p.phone })),
      total: b.total,
      page: b.page,
      pageSize: b.page_size,
    } satisfies DirectoryPage,
  };
}
