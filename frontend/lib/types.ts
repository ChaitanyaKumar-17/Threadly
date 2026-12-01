export type ThreadMode = "chat" | "series";

export interface Thread {
  id: number;
  lg_thread_id: string;
  title: string;
  mode: ThreadMode;
  pinned: boolean;
  archived: boolean;
  tone: string | null;
  style_guide: string | null;
  series_niche: string | null;
  series_audience: string | null;
  series_total_days: number | null;
  series_outline_json: string | null;
  conversation_summary: string;
  posts_summary: string;
  created_at: string;
  updated_at: string;
  has_pending_review: boolean;
  current_day: number | null;
  posts_count: number;
}

export interface ThreadCreateInput {
  mode: ThreadMode;
  title?: string;
  tone?: string;
  style_guide?: string;
  series_niche?: string;
  series_audience?: string;
  series_total_days?: number;
}

export interface ThreadUpdateInput {
  title?: string;
  pinned?: boolean;
  archived?: boolean;
  tone?: string | null;
  style_guide?: string | null;
  series_niche?: string | null;
  series_audience?: string | null;
  series_total_days?: number | null;
}

export interface AppSettings {
  dry_run: boolean;
  llm_provider: string;
  llm_model: string;
  llm_fast_model: string;
  default_tone: string;
  default_style_guide: string;
  default_hashtags: string;
  emoji_policy: string;
  series_marker_format: string;
  groq_configured: boolean;
  tavily_configured: boolean;
  linkedin_configured: boolean;
}

export interface AppSettingsUpdate {
  dry_run?: boolean;
  llm_model?: string;
  llm_fast_model?: string;
  default_tone?: string;
  default_style_guide?: string;
  default_hashtags?: string;
  emoji_policy?: string;
  series_marker_format?: string;
}

export interface ChatMessage {
  id: number;
  thread_id: number;
  post_id: number | null;
  role: string;
  content: string;
  meta_json: string | null;
  created_at: string;
}

export interface DraftItem {
  id: number;
  post_id: number;
  version: number;
  text: string;
  origin: string;
  feedback: string | null;
  created_at: string;
}

export interface PostSource {
  id: number;
  title: string;
  url: string;
  snippet: string;
}

export interface ImageItem {
  id: number;
  thread_id: number;
  post_id: number | null;
  filename: string;
  mime_type: string;
  size_bytes: number;
  alt_text: string | null;
  position: number;
  linkedin_image_urn: string | null;
  url: string;
  created_at: string;
}

export interface PostItem {
  id: number;
  thread_id: number;
  day_number: number | null;
  topic: string | null;
  status: string;
  final_text: string | null;
  summary: string | null;
  sources: PostSource[];
  linkedin_urn: string | null;
  linkedin_url: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  drafts: DraftItem[];
  images: ImageItem[];
}

export interface InterruptPayload {
  type?: string;
  post_id?: number;
  draft?: string;
  draft_version?: number;
  sources?: PostSource[];
  critique?: { passed: boolean; issues: string[] } | null;
  char_count?: number;
  char_limit?: number;
}

export interface ThreadStateResponse {
  thread_id: number;
  lg_thread_id: string;
  has_pending_interrupt: boolean;
  interrupt_payload: InterruptPayload | null;
  current_post: PostItem | null;
}

export type ResumeAction = "approve" | "save_only" | "regenerate" | "re_research" | "update" | "reject";

export interface ResumeDecisionInput {
  action: ResumeAction;
  text?: string;
  feedback?: string;
  selected_text?: string;
  confirm_publish?: boolean;
}

export interface OutlineItem {
  day: number;
  topic: string;
  angle: string;
}

export interface ConvertToSeriesInput {
  series_niche: string;
  series_audience?: string;
  series_total_days?: number;
  tone?: string;
}

export interface LinkedInStatus {
  connected: boolean;
  name: string | null;
  person_urn: string | null;
  expires_at: string | null;
  days_until_expiry: number | null;
  expiring_soon: boolean;
  scopes: string | null;
}

export interface SearchResult {
  thread_id: number;
  thread_title: string;
  thread_mode: ThreadMode;
  kind: string;
  ref_id: number;
  snippet: string;
}




