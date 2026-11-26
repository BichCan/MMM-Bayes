import { useState } from "react";
import { adminApi } from "../../../api/admin.js";
import { ErrorState } from "../../../components/ui/AsyncState.jsx";
import TabBar from "../../../components/ui/TabBar.jsx";
import { useApi } from "../../../hooks/useApi.js";
import { AdminHeader } from "../ui.jsx";
import CategoriesPanel from "./CategoriesPanel.jsx";
import PriorsCatalog from "./PriorsCatalog.jsx";

const TABS = [["catalog", "Danh mục prior"], ["categories", "Phân loại"]];

export default function PriorsPage() {
  const [tab, setTab] = useState("catalog");
  const categories = useApi((o) => adminApi.categories.list(o), []);
  const distributions = useApi((o) => adminApi.distributions(o), [], { isEmpty: () => false });

  return (
    <>
      <AdminHeader title="Prior" description="Prior dùng chung cho mọi dự án: ROI theo ngành và kênh, tham số adstock, bão hòa, nền và nhiễu. Sửa ở đây chỉ áp dụng cho lần fit mới." />
      <TabBar label="Khu quản lý prior" tabs={TABS} value={tab} onChange={setTab} />
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="flex flex-col gap-4">
        {distributions.status === "error" && <ErrorState error={distributions.error} onRetry={distributions.reload} title="Không tải được danh mục phân phối" />}
        {tab === "catalog" ? (
          <PriorsCatalog categories={categories.data ?? []} distributions={distributions.data ?? []} onChanged={categories.reload} />
        ) : (
          <CategoriesPanel query={categories} onChanged={categories.reload} />
        )}
      </div>
    </>
  );
}
