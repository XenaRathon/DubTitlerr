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

export interface SubtitleFormat {
  format: 'ass' | 'srt';
  label: string;
  path: string;
  sha256: string;
  compressed_sha256?: string;
  uncompressed_sha256?: string;
}
export interface SubtitleMatch {
  show: string;
  season: string;
  episode_title: string;
  duration_seconds: number;
  duration_delta_seconds: number;
  status: 'reviewed' | 'partially_reviewed' | 'unreviewed';
  sha256: string;
  source: {
    repo: string;
    ref: string;
    manifest: string;
    manifest_sha256: string;
    source_stamp?: string | null;
  };
  formats: SubtitleFormat[];
}
export interface SubtitleLookup {
  found: boolean;
  stem: string;
  show: string;
  season: string;
  local: { episode_title: string; duration_seconds: number };
  reason?: string;
  match: SubtitleMatch | null;
  downloadable: boolean;
  blocked_reason: string;
}
export interface SubtitleDownloadResult {
  ok: boolean;
  stem: string;
  format: 'ass' | 'srt';
  filename: string;
  sha256: string;
  uncompressed_sha256: string | null;
  bytes: number;
  origin: 'shared';
  source: SubtitleMatch['source'];
  status: 'reviewed' | 'partially_reviewed' | 'unreviewed';
  duration_seconds: number;
  duration_delta_seconds: number;
  verified: string[];
}
