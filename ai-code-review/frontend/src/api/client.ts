const BASE = '/api';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`API error ${res.status}: ${err}`);
  }
  return res.json();
}

// ─── Types ────────────────────────────────────────

export interface ReviewResponse {
  id: string;
  status: string;
  created_at: string;
}

export interface FindingOut {
  id: string;
  session_id: string;
  file_path: string;
  line_start: number;
  line_end: number;
  severity: string;
  category: string;
  title: string;
  description: string;
  suggested_fix: string | null;
  code_snippet: string | null;
  status: string;
  human_note: string | null;
  created_at: string;
}

export interface ReviewDetail {
  id: string;
  source_type: string;
  status: string;
  summary: string | null;
  overall_score: number | null;
  total_files: number;
  total_findings: number;
  accepted: number;
  rejected: number;
  edited: number;
  input_tokens: number;
  output_tokens: number;
  cost: number;
  duration_ms: number;
  parent_session_id: string | null;
  filename: string | null;
  findings: FindingOut[];
  created_at: string;
  completed_at: string | null;
}

export interface ReviewListItem {
  id: string;
  source_type: string;
  status: string;
  filename: string | null;
  total_findings: number;
  accepted: number;
  input_tokens: number;
  output_tokens: number;
  cost: number;
  created_at: string;
}

export interface FindingUpdate {
  status: 'accepted' | 'rejected' | 'edited' | 'pending';
  human_note?: string;
  edited_fix?: string;
}

// ─── API calls ────────────────────────────────────

export async function createReview(data: {
  source_type: string;
  content?: string;
  language?: string;
  filename?: string;
  git_url?: string;
  git_branch?: string;
  parent_session_id?: string;
  incremental?: boolean;
}): Promise<ReviewResponse> {
  return request('/review', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function uploadFile(file: File, parent_session_id?: string): Promise<ReviewResponse> {
  const form = new FormData();
  form.append('file', file);
  if (parent_session_id) form.append('parent_session_id', parent_session_id);
  const res = await fetch(`${BASE}/review/upload`, { method: 'POST', body: form });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  return res.json();
}

export async function getReview(id: string): Promise<ReviewDetail> {
  return request(`/review/${id}`);
}

export async function updateFinding(
  sessionId: string, findingId: string, update: FindingUpdate
): Promise<FindingOut> {
  return request(`/review/${sessionId}/findings/${findingId}`, {
    method: 'PUT',
    body: JSON.stringify(update),
  });
}

export interface ReviewListResponse {
  items: ReviewListItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface DiffFindingItem {
  id: string;
  file_path: string;
  line_start: number;
  line_end: number;
  severity: string;
  category: string;
  title: string;
  description: string;
  suggested_fix: string | null;
}

export interface DiffResult {
  fixed: DiffFindingItem[];
  remaining: { old: DiffFindingItem; new: DiffFindingItem }[];
  new: DiffFindingItem[];
  fixed_count: number;
  remaining_count: number;
  new_count: number;
}

export async function getReviewDiff(sessionId: string): Promise<DiffResult> {
  return request(`/review/${sessionId}/diff`);
}

export async function listReviews(skip = 0, limit = 20): Promise<ReviewListResponse> {
  return request(`/review?skip=${skip}&limit=${limit}`);
}

export async function retryReview(sessionId: string): Promise<ReviewResponse> {
  return request(`/review/${sessionId}/retry`, { method: 'POST' });
}

export async function notifyWebhook(sessionId: string): Promise<{ ok: boolean }> {
  return request(`/webhook/${sessionId}/notify`, { method: 'POST' });
}
