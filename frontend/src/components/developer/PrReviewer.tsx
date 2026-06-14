import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { GitPullRequest, MessageSquarePlus, RefreshCw } from 'lucide-react';
import { listPullRequests, reviewPullRequest } from '@/api/developer';
import Card from '@/components/common/Card';
import Spinner from '@/components/common/Spinner';
import SeverityCounts from '@/components/common/SeverityCounts';
import MarkdownView from '@/components/common/MarkdownView';
import type { Provider, PullRequest } from '@/types';

interface Props {
  provider: Provider;
  project: string;
  repository: string | null;
}

export default function PrReviewer({ provider, project, repository }: Props) {
  const [selected, setSelected] = useState<number | null>(null);
  const [postComment, setPostComment] = useState(true);

  const prs = useQuery({
    queryKey: ['pull-requests', provider, project, repository],
    queryFn: () => listPullRequests(project, repository!, provider),
    enabled: !!project && !!repository,
  });

  const review = useMutation({
    mutationFn: (pr: PullRequest) =>
      reviewPullRequest({
        provider,
        project,
        repository: repository!,
        pr_id: pr.id,
        source_branch: pr.source_branch,
        target_branch: pr.target_branch,
        title: pr.title,
        post_comment: postComment,
      }),
  });

  const runReview = (pr: PullRequest) => {
    setSelected(pr.id);
    review.mutate(pr);
  };

  return (
    <Card
      title="Pull request reviewer"
      right={
        <button
          className="btn btn-ghost"
          disabled={!project || !repository || prs.isFetching}
          onClick={() => prs.refetch()}
        >
          {prs.isFetching ? <Spinner label="Loading…" /> : <><RefreshCw size={16} /> Refresh</>}
        </button>
      }
    >
      <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, marginBottom: 12 }}>
        <input
          type="checkbox"
          checked={postComment}
          onChange={(e) => setPostComment(e.target.checked)}
        />
        Post findings as a comment on the PR (when violations are found)
      </label>

      {prs.isError && (
        <p style={{ color: 'var(--danger)', fontSize: 13 }}>
          {(prs.error as Error).message}
        </p>
      )}

      {prs.data && (
        <div style={{ overflowX: 'auto', width: '100%' }}>
          <table className="table" style={{ minWidth: 720 }}>
            <thead>
              <tr>
                <th>PR</th>
                <th>Title</th>
                <th>Branches</th>
                <th>Author</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {prs.data.map((pr) => (
                <tr key={pr.id}>
                  <td>
                    <a href={pr.url} target="_blank" rel="noreferrer">#{pr.id}</a>
                  </td>
                  <td>{pr.title}</td>
                  <td style={{ fontSize: 12 }}>
                    <code>{pr.source_branch}</code> → <code>{pr.target_branch}</code>
                  </td>
                  <td style={{ fontSize: 12 }}>{pr.author}</td>
                  <td>
                    <button
                      className="btn btn-primary"
                      disabled={review.isPending && selected === pr.id}
                      onClick={() => runReview(pr)}
                    >
                      {review.isPending && selected === pr.id ? (
                        <Spinner label="Reviewing…" />
                      ) : (
                        <><MessageSquarePlus size={16} /> Review &amp; comment</>
                      )}
                    </button>
                  </td>
                </tr>
              ))}
              {!prs.data.length && (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-2)' }}>
                    No active pull requests.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {review.isError && (
        <p style={{ color: 'var(--danger)', fontSize: 13, marginTop: 12 }}>
          {(review.error as Error).message}
        </p>
      )}

      {review.data && (
        <div style={{ marginTop: 16, paddingTop: 16, borderTop: '1px solid var(--border)' }}>
          <h4 style={{ margin: '0 0 8px' }}>
            <GitPullRequest size={16} style={{ verticalAlign: 'middle', marginRight: 6 }} />
            Results for PR #{review.data.pr_id}
          </h4>

          <SeverityCounts
            findings={[...review.data.review.findings, ...review.data.security.findings]}
          />

          {review.data.comment_posted ? (
            <p style={{ color: 'var(--success)', fontSize: 13 }}>
              ✅ Comment posted to the PR
              {review.data.comment_url ? (
                <>
                  {' → '}
                  <a href={review.data.comment_url} target="_blank" rel="noreferrer">
                    view comment
                  </a>
                </>
              ) : null}
            </p>
          ) : review.data.comment_error ? (
            <p style={{ color: 'var(--danger)', fontSize: 13 }}>
              Comment not posted: {review.data.comment_error}
            </p>
          ) : (
            <p style={{ color: 'var(--text-2)', fontSize: 13 }}>
              {review.data.review.findings.length || review.data.security.findings.length
                ? 'Comment posting was disabled.'
                : 'No violations found — nothing to comment.'}
            </p>
          )}

          <MarkdownView markdown={review.data.comment_markdown} />
        </div>
      )}

      {!prs.data && !prs.isFetching && (
        <p style={{ color: 'var(--text-2)', fontSize: 13, margin: 0 }}>
          Pick a repository above to list its active pull requests. DevLab runs
          the best-practice adviser and security scanner on each PR's changes and
          can post the findings as a comment back on the PR.
        </p>
      )}
    </Card>
  );
}
