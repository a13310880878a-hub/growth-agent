import { cn } from "../lib/utils";

export function Card({ className, children }) {
  return <section className={cn("rounded-2xl border border-line bg-white shadow-card", className)}>{children}</section>;
}

export function CardHeader({ title, description, action, className }) {
  return <div className={cn("flex items-start justify-between gap-4 px-5 pt-5 md:px-6", className)}><div><h2 className="text-sm font-semibold tracking-tight">{title}</h2>{description && <p className="mt-1 text-xs leading-5 text-muted">{description}</p>}</div>{action}</div>;
}

const badgeStyles = {
  green: "bg-brand-soft text-brand-dark", amber: "bg-amber-soft text-amber-text", red: "bg-rose-soft text-rose-text", gray: "bg-[#f0f3f1] text-[#68756f]", blue: "bg-[#ebf2ff] text-[#426bb3]",
};
export function Badge({ children, tone = "gray", className }) {
  return <span className={cn("inline-flex items-center rounded-full px-2.5 py-1 text-[10px] font-semibold", badgeStyles[tone] || badgeStyles.gray, className)}>{children}</span>;
}

export function Progress({ value = 0, color = "bg-brand" }) {
  return <div className="h-1.5 overflow-hidden rounded-full bg-[#edf1ee]"><div className={cn("h-full rounded-full transition-all", color)} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} /></div>;
}

export function PageTitle({ eyebrow, title, description, action }) {
  return <div className="mb-7 flex flex-wrap items-end justify-between gap-4"><div>{eyebrow && <p className="mb-2 text-[10px] font-bold uppercase tracking-[.15em] text-brand">{eyebrow}</p>}<h1 className="text-[25px] font-semibold tracking-[-.04em] md:text-[30px]">{title}</h1>{description && <p className="mt-2 max-w-2xl text-[13px] leading-6 text-muted">{description}</p>}</div>{action}</div>;
}

export function EmptyState({ title, detail }) {
  return <div className="grid min-h-40 place-items-center px-5 text-center"><div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs text-muted">{detail}</p></div></div>;
}
