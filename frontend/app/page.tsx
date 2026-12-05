import Dashboard from "@/components/Dashboard";
import { getJson, type Comparison } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function Page() {
  return <Dashboard data={await getJson<Comparison>("/api/comparison")} />;
}
