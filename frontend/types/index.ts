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
