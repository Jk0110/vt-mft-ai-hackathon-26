import { useMutation } from '@tanstack/react-query';
import { ShieldAlert } from 'lucide-react';
import { securityScan } from '@/api/developer';
import Card from '@/components/common/Card';
import Spinner from '@/components/common/Spinner';
import SeverityBadge from '@/components/common/SeverityBadge';
import SeverityCounts from '@/components/common/SeverityCounts';
import type { Provider } from '@/types';

interface Props {
  provider: Provider;
  project: string;
  repository: string | null;
  branch: string | null;
}

export default function SecurityScanner({ provider, project, repository, branch }: Props) {
  const mutation = useMutation({
    mutationFn: () =>
      securityScan({ provider, project, repository: repository!, branch: branch!, base_branch: 'main' }),
  });

  const disabled = !project || !repository || !branch || mutation.isPending;

  return (
    <Card
      title="Security scanner"
      right={
        <button
          className="btn btn-danger"
          disabled={disabled}
          onClick={() => mutation.mutate()}
        >
          {mutation.isPending ? <Spinner label="Scanning…" /> : <><ShieldAlert size={16} /> Run security scan</>}
        </button>
      }
    >
      {mutation.isError && (
        <p style={{ color: 'var(--danger)', fontSize: 13 }}>
          {(mutation.error as Error).message}
        </p>
      )}

      {mutation.data && (
        <div style={{ overflowX: 'auto', width: '100%' }}>
        {mutation.data.findings.length > 0 && (
          <SeverityCounts findings={mutation.data.findings} />
        )}
        <table className="table" style={{ minWidth: 920 }}>
          <thead>
            <tr>
              <th>Severity</th>
              <th>Type</th>
              <th>File</th>
              <th>Category</th>
              <th>CWE</th>
              <th>Detail</th>
              <th>Remediation</th>
            </tr>
          </thead>
          <tbody>
            {mutation.data.findings.map((f, i) => (
              <tr key={i}>
                <td><SeverityBadge severity={f.severity} /></td>
                <td>
                  <span className="badge" style={{ fontSize: 11 }}>
                    {f.scan_type === 'code' ? 'Code' : f.scan_type === 'dependency' ? 'Dependency' : 'Secret'}
                  </span>
                </td>
                <td><code style={{ fontSize: 12 }}>{f.file}:{f.line}</code></td>
                <td>{f.category}</td>
                <td>
                  {f.cwe ? (
                    <a
                      href={`https://cwe.mitre.org/data/definitions/${f.cwe.replace(/\D/g, '')}.html`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {f.cwe}
                    </a>
                  ) : (
                    <code style={{ fontSize: 12 }}>{f.masked_value}</code>
                  )}
                </td>
                <td style={{ fontSize: 12 }}>{f.description ?? <code style={{ fontSize: 12 }}>{f.masked_value}</code>}</td>
                <td>{f.remediation}</td>
              </tr>
            ))}
            {!mutation.data.findings.length && (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', color: 'var(--text-2)' }}>
                  No security issues detected.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        </div>
      )}

      {!mutation.data && !mutation.isPending && (
        <p style={{ color: 'var(--text-2)', fontSize: 13, margin: 0 }}>
          GitHub Advanced Security-style scan: secret scanning (hard-coded keys,
          tokens, connection strings) plus code scanning (SAST) for exploitable
          vulnerabilities with CWE references. Secrets are masked before display.
        </p>
      )}
    </Card>
  );
}
