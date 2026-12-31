export interface Envelope<T> {
  ok: boolean;
  data: T;
  error: { code: string; message: string } | null;
  meta: { ts: string; level?: string };
}

export type AccountStatus = 'logged_in' | 'expired' | 'missing';

export interface ProviderInfo {
  id: string;
  label: string;
  auth: string;
}

export interface RefreshTargetState {
  last_success: string | null;
  last_error: string | null;
  failures: number;
  next_auto_in: number;
}

export interface RefreshState {
  running: boolean;
  active: string | null;
  pending: string[];
  targets: Record<string, RefreshTargetState>;
}

export interface ExpiryInfo {
  at: string;
  reason: string;
}

export interface AuthProbeState {
  running: boolean;
  last_run: string | null;
  sources: Record<string, { state: string; error: string | null; checked_at: string | null }>;
}

export interface Status {
  accounts: Record<string, AccountStatus>;
  providers: ProviderInfo[];
  expiry?: Record<string, ExpiryInfo | null>;
  auth_probe?: AuthProbeState | null;
  tools: number;
  migration: { schema_version: number; legacy_import_at: string | null };
  refresh?: RefreshState | null;
}

export interface Health {
  status: string;
  version: string;
}

export interface Settings {
  lan_enabled: boolean;
  theme: string;
  language: string;
  notifications: boolean;
  port: number;
}

export interface AuditEntry {
  id: number;
  tool_id: string | null;
  action: string;
  target: string | null;
  detail: string | null;
  created_at: string;
}

export interface NotificationEntry {
  id: number;
  tool_id: string | null;
  title: string;
  body: string;
  level: 'info' | 'success' | 'warning' | 'error';
  body_length: number;
  created_at: string;
}

export interface DeviceInfo {
  id: string;
  name: string;
  paired_at: string;
  last_seen: string | null;
}

export interface PairCode {
  code: string;
  expires_in: number;
}

export interface AuthResult {
  ok: boolean;
  done?: boolean;
  token?: string;
  qr_png?: string;
  message?: string;
  expired?: boolean;
  cancelled?: boolean;
  token_saved?: boolean;
  cookie_count?: number;
}

export interface Todo {
  id: string;
  title: string;
  course: string;
  kind: 'work' | 'exam';
  status: string;
  deadline: string | null;
  url: string | null;
  level: 'L0' | 'L1' | 'L2';
}

export interface StudySummary {
  course_id: string;
  class_id: string;
  name: string;
  task_total: number;
  task_done: number;
  task_percent: number;
  task_rank: number | null;
  class_size: number | null;
  sign_total: number;
  sign_attended: number;
  sign_absent: number;
  sign_percent: number;
  work_total: number;
  work_done: number;
  work_score: number | null;
  scanned_at: string;
  ended: boolean;
  level: 'L1';
}

export interface StudyOverview {
  scanned_at: string | null;
  items: StudySummary[];
  level: 'L1';
}

export interface StudyCandidate {
  course_id: string;
  class_id: string;
  name: string;
  teacher: string;
  ended: boolean;
  status: 'active' | 'completed' | 'ended' | 'unknown';
  scanned_at: string;
  task_total: number;
  task_done: number;
  task_percent: number;
  task_rank: number | null;
  class_size: number | null;
  sign_total: number;
  sign_attended: number;
  sign_percent: number;
  work_total: number;
  work_done: number;
  work_score: number | null;
  in_term: boolean;
  level: 'L1';
}

export interface StudySignRecord {
  active_id: string;
  name: string;
  teacher: string;
  started_at: string;
  status: string;
  sign_type: string;
  timing_phase: string;
  timing_minutes: number | null;
  level: 'L1';
}

export interface StudyTaskPoint {
  chapter: string;
  label: string;
  name: string;
  kind: string;
  status: string;
  duration: string;
  watched: string;
  complete_time: string;
  level: 'L1';
}

export interface StudyTeacherHabit {
  teacher: string;
  total: number;
  courses: string[];
  methods: Array<{ label: string; count: number }>;
  statuses: Array<{ label: string; count: number }>;
  phases: Array<{ label: string; count: number }>;
  typical_before_minutes: number | null;
  typical_during_minutes: number | null;
  typical_after_minutes: number | null;
  common_starts: Array<{ label: string; count: number }>;
  weekdays: Array<{ label: string; count: number }>;
  periods: Array<{ label: string; count: number }>;
  last: string | null;
  average_gap_days: number | null;
  recent: Array<{
    name: string; course: string; started_at: string; status: string;
    sign_type: string; timing_phase: string; timing_minutes: number | null;
  }>;
  level: 'L1';
}

export interface StudyTeacherOverview {
  habits: StudyTeacherHabit[];
  courses: number;
  sign_total: number;
  unmatched: number;
  level: 'L1';
}

export interface StudyScanStatus {
  confirmed: boolean;
  tracked: number;
  tracked_ids: string[];
  last_full_scan_at: string | null;
  last_scan_at: string | null;
  warning: string;
  running: boolean;
  scanning: boolean;
  scope: string | null;
  last_scope: string | null;
  done: number;
  total: number;
  course: string | null;
  last_run: string | null;
}

export interface StudyDetail {
  summary: StudySummary;
  sign_records: StudySignRecord[];
  task_points: StudyTaskPoint[];
  warnings: string[];
  habits: StudyTeacherHabit[];
  level: 'L1';
}

export interface Message {
  id: string;
  title: string;
  sender: string;
  sent_at: string | null;
  unread: boolean;
  summary: string;
  url: string | null;
  level: 'L0' | 'L1' | 'L2';
}

export interface News {
  id: string;
  channel: string;
  title: string;
  url: string;
  published_at: string | null;
  department: string | null;
  summary: string;
  content_text: string;
  attachments: Array<{ name: string; url: string; ext: string }>;
  images: string[];
  pdf_url: string;
  level: 'L0' | 'L1' | 'L2';
}

export interface Course {
  id: string;
  name: string;
  teacher: string | null;
  room: string | null;
  weekday: number | null;
  periods: string | null;
  weeks: string | null;
  level: 'L0' | 'L1' | 'L2';
}

export interface ScheduleEvent {
  week: number;
  day_index: number;
  date: string;
  time: string;
  period: string;
  course: string;
  room: string;
  type_name?: string;
}

export interface Schedule {
  semester: string | null;
  week1_monday: string | null;
  weekly: ScheduleEvent[];
  daily: ScheduleEvent[];
  reason: string | null;
  level: 'L0' | 'L1' | 'L2';
}

export interface ToolCapabilities {
  data?: string[];
  http?: string[];
  storage?: string[];
  jobs?: boolean;
  notify?: boolean;
  ui?: string[];
}

export interface ToolPresentation {
  label: string;
  group: 'campus' | 'community' | 'platform';
  icon: string;
  order: number;
}

export interface ToolRecord {
  id: string;
  name: string;
  version: string;
  state: string;
  api?: number;
  summary?: string;
  error?: string;
  faults?: number;
  source?: 'builtin' | 'community';
  capabilities?: ToolCapabilities;
  presentation?: ToolPresentation | null;
  pages?: Array<{ name: string; title: string }>;
  [key: string]: unknown;
}

export interface SchemaField {
  name: string;
  label: string;
  type: 'text' | 'password' | 'number' | 'select' | 'date' | 'checkbox';
  required?: boolean;
  options?: string[];
  default?: unknown;
}

export interface SchemaListItem {
  title: string;
  subtitle?: string;
  meta?: string;
  url?: string;
  action?: string;
  level?: 'L0' | 'L1';
}

export interface SchemaBlock {
  type: string;
  text?: string;
  level?: number;
  items?: SchemaListItem[];
  columns?: Array<{ key: string; label: string }>;
  rows?: Array<Array<string | number | boolean | null>>;
  title?: string;
  blocks?: SchemaBlock[];
  label?: string;
  value?: string;
  target?: string;
  fields?: SchemaField[];
  submit_label?: string;
  action?: string;
  chart?: 'bar' | 'line' | 'pie';
  labels?: string[];
  series?: Array<{ name: string; data: number[] }>;
}

export interface SchemaPage extends SchemaBlock {
  type: 'page';
  blocks: SchemaBlock[];
}

export interface ToolActionResult {
  result?: { reload?: boolean; message?: string } | null;
}

export interface RefreshResult {
  started: boolean;
  targets: string[];
  reason?: string | null;
  cooling?: string[];
}

export class ApiFailure extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = 'ApiFailure';
    this.code = code;
  }
}

export function messageOf(err: unknown): string {
  return err instanceof ApiFailure ? err.message : '请求失败，请稍后重试';
}

const TIMEOUT_MS = 15_000;

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = TIMEOUT_MS): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (init.body !== undefined) headers['Content-Type'] = 'application/json';
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      signal: controller.signal,
      headers: { ...headers, ...(init.headers as Record<string, string> | undefined) },
    });
  } catch (error) {
    const aborted = controller.signal.aborted;
    throw new ApiFailure(
      aborted ? 'timeout' : 'network_error',
      aborted
        ? '本机服务响应超时，请稍后重试'
        : '无法连接本机服务，请先启动看板（双击仓库根目录的「启动.cmd」，或运行 .venv\\Scripts\\python.exe App\\Main.py）',
    );
  } finally {
    window.clearTimeout(timer);
  }
  const body = (await response.json().catch(() => null)) as Envelope<T> | null;
  if (!body) {
    throw new ApiFailure('invalid_response', `服务返回了无法解析的内容（HTTP ${response.status}）`);
  }
  if (!body.ok || body.error) {
    throw new ApiFailure(body.error?.code ?? 'internal_error', body.error?.message ?? '请求失败');
  }
  return body.data;
}

const get = <T>(path: string): Promise<T> => request<T>(path);
const post = <T>(path: string, payload?: unknown): Promise<T> =>
  request<T>(path, { method: 'POST', body: payload == null ? undefined : JSON.stringify(payload) });
const put = <T>(path: string, payload: unknown): Promise<T> =>
  request<T>(path, { method: 'PUT', body: JSON.stringify(payload) });
const del = <T>(path: string): Promise<T> => request<T>(path, { method: 'DELETE' });

interface ToolList {
  items: ToolRecord[];
}

export const api = {
  health: (): Promise<Health> => get<Health>('/api/health'),
  status: (): Promise<Status> => get<Status>('/api/status'),
  settings: (): Promise<Settings> => get<Settings>('/api/settings'),
  saveSettings: (patch: Partial<Settings>): Promise<{ updated: string[] }> =>
    put<{ updated: string[] }>('/api/settings', patch),
  audit: (limit = 50): Promise<AuditEntry[]> => get<AuditEntry[]>(`/api/audit?limit=${limit}`),
  notifications: (limit = 20): Promise<NotificationEntry[]> =>
    get<NotificationEntry[]>(`/api/notifications?limit=${limit}`),
  devices: (): Promise<DeviceInfo[]> =>
    get<{ items: DeviceInfo[] }>('/api/devices').then((body) => body.items),
  startPair: (name = ''): Promise<PairCode> => post<PairCode>('/api/devices/pair/start', { name }),
  revokeDevice: (id: string): Promise<{ id: string }> =>
    del<{ id: string }>(`/api/devices/${encodeURIComponent(id)}`),
  qrStart: (provider: string): Promise<AuthResult> =>
    post<AuthResult>(`/api/auth/${provider}/qr/start`),
  qrPoll: (provider: string, token: string): Promise<AuthResult> =>
    get<AuthResult>(`/api/auth/${provider}/qr/poll?token=${encodeURIComponent(token)}`),
  loginPassword: (provider: string, username: string, password: string): Promise<AuthResult> =>
    post<AuthResult>(`/api/auth/${provider}/password`, { username, password }),
  refreshLogin: (provider: string): Promise<AuthResult> =>
    post<AuthResult>(`/api/auth/${provider}/refresh`),
  logout: (provider: string): Promise<{ provider: string; logged_in: boolean }> =>
    del<{ provider: string; logged_in: boolean }>(`/api/auth/${provider}`),
  todos: (): Promise<Todo[]> => get<Todo[]>('/api/data/todos'),
  messages: (): Promise<Message[]> => get<Message[]>('/api/data/messages'),
  schedule: (): Promise<Schedule> => get<Schedule>('/api/data/schedule'),
  courses: (): Promise<Course[]> => get<Course[]>('/api/data/courses'),
  news: (): Promise<News[]> => get<News[]>('/api/data/news'),
  studyOverview: (): Promise<StudyOverview> => get<StudyOverview>('/api/data/study/overview'),
  studyCandidates: (): Promise<StudyCandidate[]> => get<StudyCandidate[]>('/api/data/study/candidates'),
  studyTeachers: (): Promise<StudyTeacherOverview> =>
    get<StudyTeacherOverview>('/api/data/study/teachers'),
  studyStatus: (): Promise<StudyScanStatus> => get<StudyScanStatus>('/api/data/study/status'),
  studyScan: (): Promise<{ started: boolean }> => post<{ started: boolean }>('/api/data/study/scan'),
  studyTracked: (courseIds: string[]): Promise<{ saved: number }> =>
    put<{ saved: number }>('/api/data/study/tracked', { course_ids: courseIds }),
  studyDetail: (courseId: string): Promise<StudyDetail> =>
    request<StudyDetail>(`/api/data/study/${encodeURIComponent(courseId)}`, {}, 60_000),
  studyRefreshDetail: (courseId: string): Promise<StudyDetail> =>
    post<StudyDetail>(`/api/data/study/${encodeURIComponent(courseId)}/refresh`),
  studyRefresh: (): Promise<{ started: boolean }> => post<{ started: boolean }>('/api/data/study/refresh'),
  refreshData: (targets: string[] | null = null, force = false): Promise<RefreshResult> =>
    post<RefreshResult>('/api/data/refresh', targets ? { targets, force } : { force }),
  tools: (): Promise<ToolRecord[]> => get<ToolList>('/api/tools').then((body) => body.items),
  toolPage: (toolId: string, page: string): Promise<SchemaPage> =>
    get<SchemaPage>(`/api/tools/${toolId.split('/').map(encodeURIComponent).join('/')}/page/${encodeURIComponent(page)}`),
  toolAction: (toolId: string, action: string, payload: Record<string, unknown> | null = null): Promise<ToolActionResult> =>
    post<ToolActionResult>(`/api/tools/${toolId.split('/').map(encodeURIComponent).join('/')}/action/${encodeURIComponent(action)}`, payload),
  enableTool: (toolId: string): Promise<{ id: string; enabled: boolean }> =>
    post<{ id: string; enabled: boolean }>(`/api/tools/${toolId.split('/').map(encodeURIComponent).join('/')}/enable`),
  disableTool: (toolId: string): Promise<{ id: string; enabled: boolean }> =>
    post<{ id: string; enabled: boolean }>(`/api/tools/${toolId.split('/').map(encodeURIComponent).join('/')}/disable`),
};

/** 轮询后台刷新器，直到指定目标不再处于排队或执行中，再调用 `onDone`。
 *  只用于让手动刷新后的界面重读新快照；超时、刷新器缺席或查询失败时也会回调。 */
export function waitRefreshDone(targets: string[], onDone: () => void): void {
  let polls = 0;
  let quiet = 0;
  const tick = async (): Promise<void> => {
    polls += 1;
    if (polls > 90) {
      onDone();
      return;
    }
    let refresh: RefreshState | null | undefined;
    try {
      refresh = (await api.status()).refresh;
    } catch (err) {
      onDone();
      return;
    }
    if (!refresh || !refresh.running) {
      onDone();
      return;
    }
    const pending = refresh.pending ?? [];
    const busey = targets.includes(refresh.active ?? '')
      || pending.some((name) => targets.includes(name));
    if (busey) {
      quiet = 0;
    } else {
      quiet += 1;
      if (quiet >= 2) {
        onDone();
        return;
      }
    }
    window.setTimeout(() => void tick(), 700);
  };
  window.setTimeout(() => void tick(), 400);
}
