import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type {
  BuildPoint,
  BurndownPoint,
  VelocityPoint,
  WorkflowBucket,
} from '@/types';

const axisStyle = { fill: '#605e5c', fontSize: 11 };
const gridColor = '#edebe9';
const tooltipStyle = {
  background: '#ffffff',
  border: '1px solid #edebe9',
  borderRadius: 6,
  boxShadow: '0 3.2px 7.2px rgba(0,0,0,.132)',
  fontSize: 12,
};
const labelStyle = { color: '#323130', fontWeight: 600, fontSize: 12 };

const BLUE = '#0078d4';
const PURPLE = '#5c2d91';
const GREEN = '#107c10';
const RED = '#a4262c';
const AMBER = '#d83b01';

export function BurndownChart({ data }: { data: BurndownPoint[] }) {
  if (!data?.length) return <Empty label="No burndown data" />;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={data}>
        <CartesianGrid stroke={gridColor} strokeDasharray="3 3" />
        <XAxis dataKey="day" tick={axisStyle} />
        <YAxis tick={axisStyle} />
        <Tooltip contentStyle={tooltipStyle} labelStyle={labelStyle} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Line
          type="monotone"
          dataKey="ideal"
          stroke="#c8c6c4"
          strokeDasharray="4 4"
          dot={false}
          name="Ideal"
        />
        <Line
          type="monotone"
          dataKey="remaining"
          stroke={BLUE}
          strokeWidth={2.5}
          dot={false}
          name="Remaining"
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function WorkflowChart({ data }: { data: WorkflowBucket[] }) {
  if (!data?.length) return <Empty label="No workflow data" />;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data}>
        <CartesianGrid stroke={gridColor} strokeDasharray="3 3" />
        <XAxis dataKey="state" tick={axisStyle} />
        <YAxis tick={axisStyle} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} labelStyle={labelStyle} />
        <Bar dataKey="count" fill={BLUE} radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

const DONUT_COLORS = ['#0078d4', '#5c2d91', '#107c10', '#d83b01', '#a4262c', '#605e5c'];

export function WorkflowDonut({ data }: { data: WorkflowBucket[] }) {
  if (!data?.length) return <Empty label="No workflow data" />;
  const filtered = data.filter((d) => d.count > 0);
  if (!filtered.length) return <Empty label="No work items yet" />;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <PieChart>
        <Pie
          data={filtered}
          dataKey="count"
          nameKey="state"
          cx="50%"
          cy="50%"
          innerRadius={55}
          outerRadius={85}
          paddingAngle={2}
        >
          {filtered.map((_, i) => (
            <Cell key={i} fill={DONUT_COLORS[i % DONUT_COLORS.length]} />
          ))}
        </Pie>
        <Tooltip contentStyle={tooltipStyle} labelStyle={labelStyle} />
        <Legend
          verticalAlign="bottom"
          iconType="circle"
          wrapperStyle={{ fontSize: 11 }}
        />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function VelocityChart({ data }: { data: VelocityPoint[] }) {
  if (!data?.length) return <Empty label="No velocity history" />;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data}>
        <CartesianGrid stroke={gridColor} strokeDasharray="3 3" />
        <XAxis dataKey="sprint" tick={axisStyle} />
        <YAxis tick={axisStyle} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} labelStyle={labelStyle} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Bar dataKey="planned" fill="#c8c6c4" name="Planned" radius={[3, 3, 0, 0]} />
        <Bar dataKey="completed" fill={BLUE} name="Completed" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function BuildTrendChart({ data }: { data: BuildPoint[] }) {
  if (!data?.length) return <Empty label="No recent builds" />;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data}>
        <defs>
          <linearGradient id="okGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={GREEN} stopOpacity={0.45} />
            <stop offset="100%" stopColor={GREEN} stopOpacity={0.05} />
          </linearGradient>
          <linearGradient id="failGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={RED} stopOpacity={0.4} />
            <stop offset="100%" stopColor={RED} stopOpacity={0.05} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={gridColor} strokeDasharray="3 3" />
        <XAxis dataKey="date" tick={axisStyle} />
        <YAxis tick={axisStyle} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} labelStyle={labelStyle} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Area
          type="monotone"
          dataKey="succeeded"
          stroke={GREEN}
          fill="url(#okGradient)"
          strokeWidth={2}
          name="Succeeded"
        />
        <Area
          type="monotone"
          dataKey="failed"
          stroke={RED}
          fill="url(#failGradient)"
          strokeWidth={2}
          name="Failed"
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export const CHART_PALETTE = { BLUE, PURPLE, GREEN, RED, AMBER };

function Empty({ label }: { label: string }) {
  return (
    <div
      style={{
        height: 220,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        color: 'var(--text-3)',
        fontSize: 13,
        background: 'var(--bg-page)',
        border: '1px dashed var(--border)',
        borderRadius: 6,
      }}
    >
      {label}
    </div>
  );
}

