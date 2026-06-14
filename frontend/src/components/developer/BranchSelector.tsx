import { useQuery } from '@tanstack/react-query';
import { listBranches, listRepos } from '@/api/developer';
import type { Provider } from '@/types';

interface Props {
  provider: Provider;
  project: string;
  repository: string | null;
  branch: string | null;
  onProviderChange: (v: Provider) => void;
  onProjectChange: (v: string) => void;
  onRepoChange: (v: string | null) => void;
  onBranchChange: (v: string | null) => void;
}

export default function BranchSelector(props: Props) {
  const { provider, project, repository, branch } = props;

  const repos = useQuery({
    queryKey: ['repos', provider, project],
    queryFn: () => listRepos(project, provider),
    enabled: !!project,
  });

  const branches = useQuery({
    queryKey: ['branches', provider, project, repository],
    queryFn: () => listBranches(project, repository!, provider),
    enabled: !!project && !!repository,
  });

  const isGithub = provider === 'github';

  return (
    <div
      style={{ display: 'grid', gap: 12, gridTemplateColumns: '1fr 1fr 1fr 1fr' }}
    >
      <div className="field">
        <label>Provider</label>
        <select
          className="select"
          value={provider}
          onChange={(e) => props.onProviderChange(e.target.value as Provider)}
        >
          <option value="azure">Azure Repo</option>
          <option value="github">GitHub</option>
        </select>
      </div>
      <div className="field">
        <label>{isGithub ? 'Owner / org' : 'Project'}</label>
        <input
          className="input"
          value={project}
          placeholder={isGithub ? 'GitHub owner or org' : 'ADO project name'}
          onChange={(e) => props.onProjectChange(e.target.value)}
        />
      </div>
      <div className="field">
        <label>Repository</label>
        <select
          className="select"
          value={repository ?? ''}
          onChange={(e) => props.onRepoChange(e.target.value || null)}
          disabled={!repos.data?.length}
        >
          <option value="">{repos.isLoading ? 'Loading…' : 'Select repository'}</option>
          {repos.data?.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label>Branch</label>
        <select
          className="select"
          value={branch ?? ''}
          onChange={(e) => props.onBranchChange(e.target.value || null)}
          disabled={!branches.data?.length}
        >
          <option value="">{branches.isLoading ? 'Loading…' : 'Select branch'}</option>
          {branches.data?.map((b) => (
            <option key={b} value={b}>
              {b}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
