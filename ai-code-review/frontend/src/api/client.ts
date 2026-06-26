const BASE = '/api';

function getToken(): string | null {
  if (typeof localStorage !== 'undefined') return localStorage.getItem('review_token');
  return null;
}

export function setToken(token: string) {
  localStorage.setItem('review_token', token);
}

export function getStoredRole(): string | null {
  return localStorage.getItem('review_role');
}

export function setStoredRole(role: string) {
  localStorage.setItem('review_role', role);
}

export function clearToken() {
  localStorage.removeItem('review_token');
  localStorage.removeItem('review_role');
}

export function isLoggedIn(): boolean {
  return !!getToken();
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = { ...(options?.headers as Record<string, string> || {}) };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  if (!(options?.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(`${BASE}${url}`, { ...options, headers });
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
  file_list: string[];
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

export interface FindingPreview {
  severity: string;
  category: string;
  title: string;
  file_path: string;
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
  top_findings: FindingPreview[];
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

export async function uploadFile(file: File, parent_session_id?: string, description?: string, model_preset?: string): Promise<ReviewResponse> {
  const form = new FormData();
  form.append('file', file);
  if (parent_session_id) form.append('parent_session_id', parent_session_id);
  if (description) form.append('description', description);
  if (model_preset) form.append('model_preset', model_preset);
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const res = await fetch(`${BASE}/review/upload`, { method: 'POST', body: form, headers });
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

export async function listReviews(skip = 0, limit = 20, userId?: string): Promise<ReviewListResponse> {
  let url = `/review?skip=${skip}&limit=${limit}`;
  if (userId) url += `&user_id=${userId}`;
  return request(url);
}

export interface ModelPreset {
  id: string;
  name: string;
  model: string;
  base_url: string;
}

export interface ModelsResponse {
  models: ModelPreset[];
  default: string;
}

export async function listModels(): Promise<ModelsResponse> {
  return request('/review/models');
}

export interface ContextFileResult {
  file_id: string;
  filename: string;
  size: number;
}

export async function uploadContextFiles(files: File[]): Promise<{ file_ids: ContextFileResult[] }> {
  const form = new FormData();
  for (const f of files) form.append('files', f);
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const res = await fetch(`${BASE}/review/context-files`, { method: 'POST', body: form, headers });
  if (!res.ok) throw new Error(`Upload context files failed: ${res.status}`);
  return res.json();
}

export interface GitTreeResponse {
  files: string[];
  total: number;
}

export async function getGitTree(git_url: string, git_branch?: string): Promise<GitTreeResponse> {
  return request('/review/git-tree', {
    method: 'POST',
    body: JSON.stringify({ git_url, git_branch: git_branch || null }),
  });
}

export async function ocrReview(data: {
  repo_path: string;
  commit_hash?: string;
  from_ref?: string;
  to_ref?: string;
  description?: string;
  exclude?: string;
  mode?: string;
  scan_path?: string;
  max_tokens_budget?: number;
  selected_paths?: string[];
}): Promise<ReviewResponse> {
  return request('/review/ocr', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function listReviewUsers(): Promise<{ current_user_id: string; users: { id: string; username: string; role: string }[] }> {
  return request('/review/users');
}

export async function retryReview(sessionId: string): Promise<ReviewResponse> {
  return request(`/review/${sessionId}/retry`, { method: 'POST' });
}

export async function cancelReview(sessionId: string): Promise<{ ok: boolean }> {
  return request(`/review/${sessionId}/cancel`, { method: 'POST' });
}

export async function notifyWebhook(sessionId: string): Promise<{ ok: boolean }> {
  return request(`/webhook/${sessionId}/notify`, { method: 'POST' });
}

// ─── Auth ────────────────────────────────────────

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface UserOut {
  id: string;
  username: string;
  role: string;
  created_at: string;
}

export async function register(username: string, password: string): Promise<TokenResponse> {
  return request('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
}

export async function login(username: string, password: string): Promise<TokenResponse> {
  return request('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
}

export async function getMe(): Promise<UserOut> {
  return request('/auth/me');
}

// ─── Admin ────────────────────────────────────────

export interface AdminUser {
  id: string;
  username: string;
  role: string;
  created_at: string;
}

export async function adminListUsers(): Promise<AdminUser[]> {
  return request('/admin/users');
}

export async function adminUpdateRole(userId: string, role: string): Promise<{ ok: boolean }> {
  return request(`/admin/users/${userId}/role`, {
    method: 'PUT',
    body: JSON.stringify({ role }),
  });
}

export async function adminDeleteUser(userId: string): Promise<{ ok: boolean }> {
  return request(`/admin/users/${userId}`, { method: 'DELETE' });
}

// ─── Rules ─────────────────────────────────────────

export interface RuleItem {
  id: string;
  language: string;
  rule_type: string;
  severity: string;
  title: string;
  description: string | null;
  enabled: boolean;
  source: string;
  created_at: string | null;
}

export async function listRules(language?: string): Promise<RuleItem[]> {
  let url = '/rules';
  if (language) url += `?language=${language}`;
  return request(url);
}

export async function createRule(data: {
  language: string; rule_type: string; severity: string;
  title: string; description?: string; enabled?: boolean;
}): Promise<RuleItem> {
  return request('/rules', { method: 'POST', body: JSON.stringify(data) });
}

export async function updateRule(ruleId: string, data: {
  language: string; rule_type: string; severity: string;
  title: string; description?: string; enabled?: boolean;
}): Promise<RuleItem> {
  return request(`/rules/${ruleId}`, { method: 'PUT', body: JSON.stringify(data) });
}

export async function deleteRule(ruleId: string): Promise<{ ok: boolean }> {
  return request(`/rules/${ruleId}`, { method: 'DELETE' });
}

// ─── Ignored Rules (Whitelist) ─────────────────────

export interface IgnoredRuleItem {
  id: string;
  rule_name: string;
  rule_type: string;
  pattern: string;
  enabled: boolean;
  created_at: string | null;
}

export async function listIgnoredRules(): Promise<IgnoredRuleItem[]> {
  return request('/ignored-rules');
}

export async function createIgnoredRule(data: { rule_name: string; rule_type: string; pattern: string }): Promise<IgnoredRuleItem> {
  return request('/ignored-rules', { method: 'POST', body: JSON.stringify(data) });
}

export async function updateIgnoredRule(id: string, data: Partial<{ rule_name: string; rule_type: string; pattern: string; enabled: boolean }>): Promise<{ ok: boolean }> {
  return request(`/ignored-rules/${id}`, { method: 'PUT', body: JSON.stringify(data) });
}

export async function deleteIgnoredRule(id: string): Promise<{ ok: boolean }> {
  return request(`/ignored-rules/${id}`, { method: 'DELETE' });
}

// ─── Stats / Dashboard ─────────────────────────────

export interface StatsOverview {
  total_reviews: number;
  completed: number;
  failed: number;
  avg_score: number;
  total_cost: number;
  total_findings: number;
}

export interface TrendPoint {
  date: string;
  reviews: number;
  findings: number;
  files: number;
  avg_score: number;
  cost: number;
}

export interface NameValue {
  name: string;
  value: number;
}

export interface FindingsDist {
  by_severity: NameValue[];
  by_category: NameValue[];
}

export interface SourcesDist {
  by_source: NameValue[];
  by_status: NameValue[];
}

export async function getStatsOverview(userId?: string): Promise<StatsOverview> {
  let url = '/stats/overview';
  if (userId) url += `?user_id=${userId}`;
  return request(url);
}

export async function getStatsTrend(days = 30, userId?: string): Promise<TrendPoint[]> {
  let url = `/stats/trend?days=${days}`;
  if (userId) url += `&user_id=${userId}`;
  return request(url);
}

export async function getStatsFindings(userId?: string): Promise<FindingsDist> {
  let url = '/stats/findings';
  if (userId) url += `?user_id=${userId}`;
  return request(url);
}

export async function getStatsSources(userId?: string): Promise<SourcesDist> {
  let url = '/stats/sources';
  if (userId) url += `?user_id=${userId}`;
  return request(url);
}

export interface UserRanking {
  user_id: string;
  username: string;
  avg_score: number;
  total_reviews: number;
  critical_findings: number;
  total_files: number;
  trend_7day: number[];
}

export async function getUserRankings(days = 30): Promise<UserRanking[]> {
  return request(`/stats/user-rankings?days=${days}`);
}
