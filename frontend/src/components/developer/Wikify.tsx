import { useEffect, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { BookOpen, UploadCloud } from 'lucide-react';
import { wikify, publishWiki } from '@/api/developer';
import Card from '@/components/common/Card';
import Spinner from '@/components/common/Spinner';
import MarkdownView from '@/components/common/MarkdownView';
import type { Provider } from '@/types';

interface Props {
  provider: Provider;
  project: string;
  repository: string | null;
  branch: string | null;
}

export default function Wikify({ provider, project, repository, branch }: Props) {
  const [wikiIdentifier, setWikiIdentifier] = useState('');
  const [pageName, setPageName] = useState('');

  const isGithub = provider === 'github';

  // Default the page name from the selected repo/branch.
  useEffect(() => {
    if (repository && branch) {
      setPageName(isGithub ? `${repository}-${branch}` : `/${repository}/${branch}`);
    }
  }, [repository, branch, isGithub]);

  const generate = useMutation({
    mutationFn: () =>
      wikify({
        provider,
        project,
        repository: repository!,
        branch: branch!,
        base_branch: 'main',
        publish_to_wiki: false,
      }),
  });

  const publish = useMutation({
    mutationFn: () =>
      publishWiki({
        provider,
        project,
        repository: repository ?? undefined,
        branch: branch ?? undefined,
        markdown: generate.data!.markdown,
        page_path: pageName,
        wiki_identifier: wikiIdentifier || undefined,
      }),
  });

  const genDisabled = !project || !repository || !branch || generate.isPending;
  const pubDisabled = !generate.data || !pageName.trim() || publish.isPending;

  return (
    <Card
      title="Wikify"
      right={
        <button className="btn btn-primary" disabled={genDisabled} onClick={() => generate.mutate()}>
          {generate.isPending ? <Spinner label="Generating…" /> : <><BookOpen size={16} /> Generate documentation</>}
        </button>
      }
    >
      {generate.isError && (
        <p style={{ color: 'var(--danger)', fontSize: 13 }}>{(generate.error as Error).message}</p>
      )}

      {generate.data && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 1fr auto',
            gap: 12,
            alignItems: 'end',
            marginBottom: 16,
            paddingBottom: 16,
            borderBottom: '1px solid var(--border)',
          }}
        >
          <div className="field" style={{ margin: 0 }}>
            <label>{isGithub ? 'Wiki page name' : 'Wiki page name / path'}</label>
            <input
              className="input"
              value={pageName}
              onChange={(e) => setPageName(e.target.value)}
              placeholder={isGithub ? 'Home or My-Feature' : '/Docs/MyFeature'}
            />
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Wiki identifier (optional)</label>
            <input
              className="input"
              value={wikiIdentifier}
              onChange={(e) => setWikiIdentifier(e.target.value)}
              placeholder="auto-detect / create"
              disabled={isGithub}
            />
          </div>
          <button className="btn btn-success" disabled={pubDisabled} onClick={() => publish.mutate()}>
            {publish.isPending ? <Spinner label="Publishing…" /> : <><UploadCloud size={16} /> {isGithub ? 'Publish to GitHub wiki' : 'Publish to ADO wiki'}</>}
          </button>
        </div>
      )}

      {publish.isError && (
        <p style={{ color: 'var(--danger)', fontSize: 13 }}>
          Publish failed: {(publish.error as Error).message}
        </p>
      )}

      {publish.data && (
        <p style={{ color: 'var(--success)', fontSize: 13 }}>
          Page {publish.data.action} →{' '}
          {publish.data.published_url ? (
            <a href={publish.data.published_url} target="_blank" rel="noreferrer">
              {publish.data.published_url}
            </a>
          ) : (
            <code>{publish.data.page_path}</code>
          )}
        </p>
      )}

      {generate.data && <MarkdownView markdown={generate.data.markdown} />}

      {!generate.data && !generate.isPending && (
        <p style={{ color: 'var(--text-2)', fontSize: 13, margin: 0 }}>
          Documents the selected repository branch — architecture overview plus
          Mermaid flow and sequence diagrams. After generating, set the page name
          and publish: on Azure the page is created/updated in the project wiki
          (auto-created when missing); on GitHub the page is created/updated in
          the repository's Wiki tab (the wiki must be initialised once via the
          GitHub UI first).
        </p>
      )}
    </Card>
  );
}
