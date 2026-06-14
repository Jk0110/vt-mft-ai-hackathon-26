import { useMutation } from '@tanstack/react-query';
import { ShieldCheck } from 'lucide-react';
import { reviewBranch } from '@/api/developer';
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

export default function BestPracticeAdviser({ provider, project, repository, branch }: Props) {
  const mutation = useMutation({
    mutationFn: () =>
      reviewBranch({ provider, project, repository: repository!, branch: branch!, base_branch: 'main' }),
  });

  const disabled = !project || !repository || !branch || mutation.isPending;

  return (
    <Card
      title="Best-practice adviser"
      right={
        <button
          className="btn btn-primary"
          disabled={disabled}
          onClick={() => mutation.mutate()}
        >
          {mutation.isPending ? <Spinner label="Reviewing…" /> : <><ShieldCheck size={16} /> Run review</>}
        </button>
      }
    >
      {mutation.isError && (
        <p style={{ color: 'var(--danger)', fontSize: 13 }}>
          {(mutation.error as Error).message}
        </p>
      )}

      {mutation.data && (
        <>
          {mutation.data.findings.length > 0 && (
            <SeverityCounts findings={mutation.data.findings} />
          )}
          <p style={{ color: 'var(--text-1)', marginTop: 0 }}>{mutation.data.summary}</p>
          <div style={{ overflowX: 'auto', width: '100%' }}>
          <table className="table" style={{ minWidth: 760 }}>
            <thead>
              <tr>
                <th>Severity</th>
                <th>File</th>
                <th>Rule</th>
                <th>Message</th>
                <th>Docs</th>
              </tr>
            </thead>
            <tbody>
              {mutation.data.findings.map((f, i) => (
                <tr key={i}>
                  <td><SeverityBadge severity={f.severity} /></td>
                  <td><code style={{ fontSize: 12 }}>{f.file}{f.line ? `:${f.line}` : ''}</code></td>
                  <td>{f.rule}</td>
                  <td>
                    {f.message}
                    {f.suggestion && (
                      <div style={{ color: 'var(--text-2)', fontSize: 12, marginTop: 4 }}>
                        Fix: {f.suggestion}
                      </div>
                    )}
                  </td>
                  <td>
                    {f.citations.map((c, j) => (
                      <a key={j} href={c.url} target="_blank" rel="noreferrer" style={{ display: 'block', fontSize: 12 }}>
                        {c.title}
                      </a>
                    ))}
                  </td>
                </tr>
              ))}
              {!mutation.data.findings.length && (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-2)' }}>
                    No issues found 🎉
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          </div>
        </>
      )}

      {!mutation.data && !mutation.isPending && (
        <p style={{ color: 'var(--text-2)', fontSize: 13, margin: 0 }}>
          Pick a project, repo and branch above, then run the review.
          DevLab will scan changed files and cite Microsoft Learn docs.
        </p>
      )}
    </Card>
  );
}
