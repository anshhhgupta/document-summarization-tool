export interface User {
  id: number;
  username: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface Document {
  id: number;
  file_name: string;
  original_name: string;
  file_type: "pdf" | "docx" | "txt";
  file_size_bytes: number | null;
  word_count: number | null;
  status: "pending" | "done" | "failed";
  upload_date: string;
}

export interface DocumentListResponse {
  items: Document[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export type SummaryType = "short" | "medium" | "detailed";

export interface Summary {
  id: number;
  document_id: number;
  summary_type: SummaryType;
  summary_text: string;
  model_used: string | null;
  processing_time_ms: number | null;
  created_at: string;
}

export interface SummaryWithDocument extends Summary {
  document_name: string;
  document_file_type: string;
}

export interface SummaryHistoryResponse {
  items: SummaryWithDocument[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface SummaryStatsResponse {
  total_summaries: number;
  by_type: Record<SummaryType, number>;
  total_documents_summarised: number;
  avg_processing_time_ms: number | null;
}

export interface SummarySearchResponse {
  items: SummaryWithDocument[];
  total: number;
  query: string;
}

export interface ApiError {
  detail: string;
  status_code?: number;
}
