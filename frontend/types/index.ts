export type Role = 'student' | 'faculty' | 'department_admin' | 'super_admin';

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  department_id?: string;
  avatar_url?: string;
}

export interface CitationItem {
  document_id: string;
  document_title: string;
  filename?: string;
  page_number: number;
  section_title?: string;
  relevance_score: number;
  snippet: string;
  academic_year?: string;
  version?: string;
  source_url?: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  answer_status: 'grounded' | 'unsupported' | 'conflicting' | 'clarification';
  reasoning_steps?: string[];
  latency_ms?: number;
  citations?: CitationItem[];
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  user_id: string;
  created_at: string;
  updated_at: string;
  message_count?: number;
}

export interface CollegeDocument {
  id: string;
  title: string;
  filename: string;
  file_type: string;
  storage_path: string;
  department_id?: string;
  document_category: string;
  academic_year: string;
  version: string;
  status: 'active' | 'superseded' | 'draft' | 'archived';
  processing_status: 'uploaded' | 'processing' | 'indexed' | 'failed';
  checksum: string;
  file_size_bytes: number;
  chunk_count: number;
  page_count: number;
  error_message?: string;
  created_at: string;
  updated_at: string;
}

export type BulkUploadStage = 'pending' | 'uploading' | 'processing' | 'completed' | 'failed';

export interface BulkUploadItemResult {
  filename: string;
  title: string;
  document_id?: string | null;
  status: string;
  stage: BulkUploadStage;
  processing_status?: string | null;
  file_size_bytes: number;
  error?: string | null;
}

export interface BulkUploadResponse {
  total_submitted: number;
  accepted_count: number;
  rejected_count: number;
  items: BulkUploadItemResult[];
}

export interface DocumentStatusItem {
  id: string;
  title: string;
  filename: string;
  processing_status: string;
  stage: BulkUploadStage;
  detail_stage?: string | null;
  chunk_count: number;
  page_count: number;
  file_size_bytes: number;
  error_message?: string | null;
}

export interface PolicyConflict {
  id: string;
  document_id_a: string;
  document_id_b: string;
  doc_a_title?: string;
  doc_b_title?: string;
  description: string;
  conflict_type: string;
  confidence: number;
  review_status: 'pending' | 'confirmed_superseded' | 'resolved' | 'dismissed';
  created_at: string;
}

export interface PolicyCitation {
  document_id: string;
  document_title: string;
  filename?: string;
  page_number: number;
  snippet: string;
}

export interface PolicyChangeItem {
  change_type: 'added' | 'removed' | 'modified';
  topic: string;
  document_a_value?: string | null;
  document_b_value?: string | null;
  practical_impact: string;
  doc_a_citation?: PolicyCitation | null;
  doc_b_citation?: PolicyCitation | null;
}

export interface PolicyCompareResponse {
  document_a_title: string;
  document_b_title: string;
  has_conflicts: boolean;
  summary: string;
  differences: Array<{ clause: string; document_a_value: string; document_b_value: string; status: string }>;
  detected_conflicts: PolicyConflict[];
  document_a_meta?: Record<string, any>;
  document_b_meta?: Record<string, any>;
  newer_document?: 'document_a' | 'document_b' | 'equal' | 'undetermined';
  newer_document_reason?: string;
  added_rules?: PolicyChangeItem[];
  removed_rules?: PolicyChangeItem[];
  modified_rules?: PolicyChangeItem[];
  citations_a?: PolicyCitation[];
  citations_b?: PolicyCitation[];
}

export interface EvaluationRun {
  id: string;
  dataset_name: string;
  pipeline_type: string;
  total_questions: number;
  metrics: {
    accuracy?: number;
    retrieval_relevance?: number;
    recall_at_k?: number;
    mrr?: number;
    avg_faithfulness?: number;
    citation_precision?: number;
    unsupported_claim_rate?: number;
    abstention_quality?: number;
    avg_latency_ms?: number;
    measured?: boolean;
  };
  created_at: string;
}

export type KnowledgeGapStatus =
  | 'pending'
  | 'under_review'
  | 'document_uploaded'
  | 'resolved'
  | 'rejected';

export interface KnowledgeGapNote {
  id: string;
  note: string;
  author_id: string;
  author_email?: string | null;
  created_at: string;
}

export interface KnowledgeGapHistoryItem {
  action: string;
  from_status?: string | null;
  to_status: string;
  actor_id?: string | null;
  actor_email?: string | null;
  note?: string;
  timestamp: string;
}

export interface KnowledgeGapVerificationResult {
  verified: boolean;
  document_id?: string;
  document_title?: string;
  matched_chunks?: number;
  evidence_snippets?: Array<{
    document_title?: string;
    page_number?: number | null;
    section_title?: string | null;
    snippet?: string;
    score?: number;
  }>;
  reason?: string;
  verified_at?: string;
}

export interface KnowledgeGapLinkedDocument {
  id: string;
  title: string;
  file_name: string;
  file_type: string;
  processing_status: string;
  chunk_count?: number;
  error_message?: string | null;
}

export interface KnowledgeGapItem {
  id: string;
  query: string;
  normalized_query: string;
  detected_topic: string;
  department_id?: string | null;
  department_name?: string | null;
  missing_detail?: string | null;
  question_variations: string[];
  user_id?: string | null;
  user_email?: string | null;
  conversation_id?: string | null;
  conversation_title?: string | null;
  status: KnowledgeGapStatus;
  occurrence_count: number;
  admin_notified: boolean;
  admin_notes: KnowledgeGapNote[];
  document_id?: string | null;
  document?: KnowledgeGapLinkedDocument | null;
  verification_result?: KnowledgeGapVerificationResult | null;
  resolution_notes?: string | null;
  rejection_reason?: string | null;
  resolved_by?: string | null;
  resolved_at?: string | null;
  activity_history: KnowledgeGapHistoryItem[];
  created_at: string;
  updated_at: string;
}

export interface KnowledgeGapStats {
  total: number;
  pending: number;
  under_review: number;
  document_uploaded: number;
  resolved: number;
  rejected: number;
  top_topics: Array<{
    topic: string;
    count: number;
    total_occurrences: number;
  }>;
}

export interface KnowledgeGapListResponse {
  items: KnowledgeGapItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
