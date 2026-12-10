"use client";

import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const colors = { cpi: "#168c73", cvr: "#4775c5", roi: "#d79a2b", retention_d1: "#8e70c4" };
const labels = { cpi: "CPI", cvr: "CVR", roi: "ROI", retention_d1: "D1 留存" };

export function MetricChart({ data, active = ["cpi", "cvr", "roi"] }) {
  const rows = data.map((item) => ({ ...item, label: item.date?.slice(5) }));
  return (
    <div className="h-[270px] w-full px-2 pb-3 pt-5">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={rows} margin={{ top: 5, right: 12, left: -18, bottom: 0 }}>
          <CartesianGrid stroke="#edf1ee" strokeDasharray="4 4" vertical={false} />
          <XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: "#91a099", fontSize: 10 }} dy={8} />
          <YAxis axisLine={false} tickLine={false} tick={{ fill: "#91a099", fontSize: 10 }} />
          <Tooltip contentStyle={{ border: "1px solid #e7ece9", borderRadius: 12, boxShadow: "0 8px 24px #17211f12", fontSize: 12 }} />
          <Legend iconType="circle" iconSize={7} wrapperStyle={{ fontSize: 10, paddingTop: 13 }} formatter={(key) => labels[key] || key} />
          {active.map((key) => <Line key={key} type="monotone" dataKey={key} stroke={colors[key]} strokeWidth={2.4} dot={{ r: 2, strokeWidth: 0, fill: colors[key] }} activeDot={{ r: 4 }} connectNulls />)}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
