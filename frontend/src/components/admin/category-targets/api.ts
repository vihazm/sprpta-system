import { api } from "@/lib/api-client";

export type CategoryTargets = {
  categories: { id: number; name: string }[];
  targets: { id: number; name: string; category_ids: number[] }[];
};

const BASE = "/api/admin/category-targets";

export const loadCategoryTargets = () => api<CategoryTargets>(BASE);

export const saveCategoryTargets = (targets: CategoryTargets["targets"]) =>
  api<CategoryTargets>(BASE, {
    method: "PUT",
    body: { targets: targets.map((t) => ({ target_id: t.id, category_ids: t.category_ids })) },
  });
