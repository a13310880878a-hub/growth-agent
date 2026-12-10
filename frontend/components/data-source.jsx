import { Database, FlaskConical } from "lucide-react";
import { Badge } from "./ui";

export function DataSource({ source, reason }) {
  const mock = source === "mock";
  const mixed = source === "mixed";
  const Icon = mock ? FlaskConical : Database;
  return <Badge title={reason || undefined} tone={mock ? "amber" : mixed ? "blue" : "green"} className="gap-1"><Icon size={11} />{mock ? (reason ? "Mock 回退" : "Mock 数据") : mixed ? "API + Mock" : "实时 API"}</Badge>;
}
