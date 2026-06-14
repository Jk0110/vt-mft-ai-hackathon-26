import { api } from './client';
import type {
  PrReviewResponse,
  Provider,
  PullRequest,
  ReviewResponse,
  SecurityScanResponse,
  WikifyResponse,
  WikiPublishResponse,
} from '@/types';

export async function listRepos(
  project: string,
  provider: Provider = 'azure',
): Promise<string[]> {
  const { data } = await api.get<{ repositories: string[] }>(
    `/api/developer/repos`,
    { params: { project, provider } },
  );
  return data.repositories;
}

export async function listBranches(
  project: string,
  repository: string,
  provider: Provider = 'azure',
): Promise<string[]> {
  const { data } = await api.get<{ branches: string[] }>(
    `/api/developer/branches`,
    { params: { project, repository, provider } },
  );
  return data.branches;
}

export async function reviewBranch(input: {
  provider?: Provider;
  project: string;
  repository: string;
  branch: string;
  base_branch?: string;
}): Promise<ReviewResponse> {
  const { data } = await api.post<ReviewResponse>(`/api/developer/review`, input);
  return data;
}

export async function securityScan(input: {
  provider?: Provider;
  project: string;
  repository: string;
  branch: string;
  base_branch?: string;
}): Promise<SecurityScanResponse> {
  const { data } = await api.post<SecurityScanResponse>(
    `/api/developer/security-scan`,
    input,
  );
  return data;
}

export async function listPullRequests(
  project: string,
  repository: string,
  provider: Provider = 'azure',
): Promise<PullRequest[]> {
  const { data } = await api.get<{ pull_requests: PullRequest[] }>(
    `/api/developer/pull-requests`,
    { params: { project, repository, provider } },
  );
  return data.pull_requests;
}

export async function reviewPullRequest(input: {
  provider?: Provider;
  project: string;
  repository: string;
  pr_id: number;
  source_branch: string;
  target_branch?: string;
  title?: string;
  post_comment?: boolean;
}): Promise<PrReviewResponse> {
  const { data } = await api.post<PrReviewResponse>(
    `/api/developer/pr/review`,
    input,
  );
  return data;
}

export async function wikify(input: {
  provider?: Provider;
  project: string;
  repository: string;
  branch: string;
  base_branch?: string;
  publish_to_wiki?: boolean;
  wiki_identifier?: string;
  wiki_path?: string;
}): Promise<WikifyResponse> {
  const { data } = await api.post<WikifyResponse>(`/api/developer/wikify`, input);
  return data;
}

export async function publishWiki(input: {
  provider?: Provider;
  project: string;
  repository?: string;
  branch?: string;
  markdown: string;
  page_path: string;
  wiki_identifier?: string;
}): Promise<WikiPublishResponse> {
  const { data } = await api.post<WikiPublishResponse>(
    `/api/developer/wiki/publish`,
    input,
  );
  return data;
}
