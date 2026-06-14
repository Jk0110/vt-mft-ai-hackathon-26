export default function Spinner({ label }: { label?: string }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, color: 'var(--text-2)' }}>
      <span className="spinner" />
      {label && <span style={{ fontSize: 13 }}>{label}</span>}
    </span>
  );
}
