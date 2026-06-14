import { useState } from 'react';
import TopBar from '@/components/layout/TopBar';
import BranchSelector from '@/components/developer/BranchSelector';
import BestPracticeAdviser from '@/components/developer/BestPracticeAdviser';
import SecurityScanner from '@/components/developer/SecurityScanner';
import Wikify from '@/components/developer/Wikify';
import PrReviewer from '@/components/developer/PrReviewer';
import Card from '@/components/common/Card';
import DevBot from '@/components/developer/DevBot';
import type { Provider } from '@/types';

const DEFAULT_PROJECT = import.meta.env.VITE_DEFAULT_ADO_PROJECT ?? '';

export default function DeveloperPage() {
  const [provider, setProvider] = useState<Provider>('azure');
  const [project, setProject] = useState<string>(DEFAULT_PROJECT);
  const [repository, setRepository] = useState<string | null>(null);
  const [branch, setBranch] = useState<string | null>(null);

  return (
    <>
      <TopBar
        title="Developer workbench"
        subtitle="Best-practice review, secret scanning, and one-click documentation for the branch you're about to merge."
        persona="DevLab"
      />

      <div style={{ marginBottom: 28 }}>
        <Card title="Pick a branch" className="hero-gradient">
          <BranchSelector
            provider={provider}
            project={project}
            repository={repository}
            branch={branch}
            onProviderChange={(v) => {
              setProvider(v);
              setProject('');
              setRepository(null);
              setBranch(null);
            }}
            onProjectChange={setProject}
            onRepoChange={(v) => {
              setRepository(v);
              setBranch(null);
            }}
            onBranchChange={setBranch}
          />
        </Card>
      </div>

      <div className="card-row" style={{ marginBottom: 28 }}>
        <BestPracticeAdviser
          provider={provider}
          project={project}
          repository={repository}
          branch={branch}
        />
        <SecurityScanner
          provider={provider}
          project={project}
          repository={repository}
          branch={branch}
        />
      </div>

      <div style={{ marginBottom: 28 }}>
        <Wikify
          provider={provider}
          project={project}
          repository={repository}
          branch={branch}
        />
      </div>

      <div style={{ marginBottom: 80 }}>
        <PrReviewer provider={provider} project={project} repository={repository} />
      </div>

      <DevBot />
    </>
  );
}
