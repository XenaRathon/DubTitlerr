export type Verdict = 'accept' | 'reject' | 'correct' | 'force' | 'remove';
export type Risk = 'words' | 'substitution' | 'punctuation';
export interface Episode {
  stem: string;
  name: string;
  season: string;
  show: string;
  pending: number;
  admitted: number;
  refused: number;
  oldest_pending_at?: string | null;
  missing_sidecar?: boolean;
  missing_sidecar_name?: string;
  removed?: number;
  restoring?: number;
  review_status?: ReviewStatus | null;
}
export type ReviewStatus = 'reviewed' | 'partially_reviewed' | 'unreviewed';
export interface ReviewDeclaration {
  by: string;
  at: string;
  lines_digest: string;
  subtitle_fingerprint: string;
}
export interface ReviewLine {
  id: string;
  start: number;
  end: number;
  text: string;
  original_text: string;
  checked: boolean;
  queued: boolean;
  correction?: string | null;
  fits?: boolean;
}
export interface EpisodeReview {
  status: ReviewStatus;
  line_count: number;
  checked_count: number;
  declared_reviewed: ReviewDeclaration | null;
  can_declare: boolean;
  blocked_reason: string | null;
  declaration_dropped: boolean;
  declaration_dropped_reason: string | null;
}
export interface RemovedLine {
  id: string;
  text: string;
  line_start: number | null;
  line_end?: number | null;
  reason?: string;
  note?: string;
}
export interface StaleChange {
  id: string;
  kind: 'correction' | 'removal' | 'restore';
  text: string;
  line_start: number | null;
  line_end?: number | null;
  saved_change: string;
  reason?: string;
  note?: string;
}
export interface Entry {
  id: string;
  index: number;
  original_text: string;
  proposed_text: string;
  stage: string;
  reason: string;
  risk: Risk;
  reference?: string;
  starts: number[];
  context: { before: string[]; after: string[] }[];
  offered: Verdict[];
  permanent: boolean;
  avg_logprob?: number;
}
export interface Shared extends Omit<
  Entry,
  'index' | 'starts' | 'context' | 'stage' | 'reason' | 'permanent'
> {
  show: string;
  episodes: number;
  pair: number;
}
export interface Draft {
  verdict: Verdict;
  text: string;
  note: string;
  reason?: string;
  line_start?: number;
}
export interface SaveResult {
  saved: number;
  error?: string;
  warning?: string;
  errors?: { index?: number; id?: string; error: string }[];
}
