'use client';

import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  BookOpen,
  Upload,
  Search,
  CheckCircle,
  AlertCircle,
  Clock,
  Trash2,
  X,
  RotateCcw,
  FileText,
  Edit3,
  Check,
  Loader2,
  Files
} from 'lucide-react';
import { api } from '@/lib/api';
import { CollegeDocument, BulkUploadStage, DocumentStatusItem } from '@/types';

const MAX_BATCH_FILES = 50;
const UPLOAD_SUB_BATCH_SIZE = 1;
const SEQUENTIAL_POLL_INTERVAL_MS = 5000;
const POLL_MAX_BACKOFF_MS = 30000;
const SEQUENTIAL_MAX_WAIT_MS = 210000;
const BATCH_STORAGE_KEY = 'campusmind_active_batch';
const SUPPORTED_EXTENSIONS = new Set(['pdf', 'docx', 'doc', 'xlsx', 'xls', 'csv', 'txt']);

const CATEGORY_OPTIONS = [
  { value: 'academic_regulations', label: 'Academic Regulations' },
  { value: 'placements', label: 'Placements & Internships' },
  { value: 'examination', label: 'Examination Guidelines' },
  { value: 'circulars', label: 'Department Circulars' },
  { value: 'general', label: 'Student Handbook / General' },
];

const DETAIL_STAGE_LABELS: Record<string, string> = {
  pending: 'Queued',
  text_extraction: 'Extracting text',
  ocr: 'Running OCR',
  chunking: 'Chunking',
  embedding_generation: 'Generating embeddings',
  vector_insertion: 'Indexing vectors',
  completed: 'Completed',
  failed: 'Failed',
};

interface QueuedUploadItem {
  localId: string;
  file?: File;
  fileName: string;
  fileSize: number;
  title: string;
  category: string;
  academicYear: string;
  customMeta: boolean;
  isEditing: boolean;
  stage: BulkUploadStage;
  detailStage?: string | null;
  documentId?: string;
  pageCount?: number;
  chunkCount?: number;
  error?: string;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function deriveDefaultTitle(filename: string): string {
  const withoutExt = filename.replace(/\.[^/.]+$/, '');
  return withoutExt.replace(/[_-]+/g, ' ').trim() || filename;
}

function isSupportedFile(filename: string): boolean {
  const ext = filename.includes('.') ? filename.split('.').pop()!.toLowerCase() : '';
  return SUPPORTED_EXTENSIONS.has(ext);
}

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<CollegeDocument[]>([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [isLoading, setIsLoading] = useState(false);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [userRole, setUserRole] = useState<'student' | 'faculty' | 'department_admin' | 'super_admin'>('student');
  const canUpload = userRole === 'faculty' || userRole === 'department_admin' || userRole === 'super_admin';

  // Bulk Upload State
  const [queue, setQueue] = useState<QueuedUploadItem[]>([]);
  const [defaultCategory, setDefaultCategory] = useState('academic_regulations');
  const [defaultYear, setDefaultYear] = useState('2025-2026');
  const [isDragging, setIsDragging] = useState(false);
  const [batchError, setBatchError] = useState<string | null>(null);
  const [isBatchUploading, setIsBatchUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const queueRef = useRef<QueuedUploadItem[]>([]);
  queueRef.current = queue;

  const loadDocuments = useCallback(async () => {
    setIsLoading(true);
    try {
      const docs = await api.listDocuments();
      setDocuments(docs);
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Load documents, sync role, and restore any persisted server-tracked batch items on mount
  useEffect(() => {
    const syncRole = () => {
      if (typeof window === 'undefined') return;
      try {
        const savedUser = localStorage.getItem('campusmind_user');
        if (savedUser) {
          const parsed = JSON.parse(savedUser);
          if (parsed?.role) setUserRole(parsed.role);
        } else {
          setUserRole('student');
        }
      } catch (e) {}
    };
    syncRole();
    window.addEventListener('roleChanged', syncRole);

    loadDocuments();
    if (typeof window !== 'undefined') {
      try {
        const saved = localStorage.getItem(BATCH_STORAGE_KEY);
        if (saved) {
          const parsed = JSON.parse(saved);
          if (Array.isArray(parsed) && parsed.length > 0) {
            setQueue(parsed);
          }
        }
      } catch (e) {}
    }
    return () => window.removeEventListener('roleChanged', syncRole);
  }, [loadDocuments]);

  // Persist server-backed items across refreshes
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const persistable = queue
      .filter((item) => item.documentId)
      .map(({ file, ...rest }) => rest);
    if (persistable.length > 0) {
      localStorage.setItem(BATCH_STORAGE_KEY, JSON.stringify(persistable));
    } else if (queue.length === 0) {
      localStorage.removeItem(BATCH_STORAGE_KEY);
    }
  }, [queue]);

  const hasActiveQueueJobs = queue.some(
    (item) => item.documentId && item.stage === 'processing'
  );
  const hasActiveVaultJobs = documents.some(
    (d) => d.processing_status === 'uploaded' || d.processing_status === 'processing'
  );
  const shouldPoll = hasActiveQueueJobs || hasActiveVaultJobs;

  // Resilient polling with exponential backoff on 502/network errors; stops when all jobs reach terminal states
  useEffect(() => {
    if (!shouldPoll) return;
    let cancelled = false;
    let timerId: ReturnType<typeof setTimeout> | null = null;
    let consecutiveErrors = 0;

    const scheduleNext = (delayMs: number) => {
      if (cancelled) return;
      timerId = setTimeout(pollStatuses, delayMs);
    };

    const pollStatuses = async () => {
      try {
        const activeQueueIds = queueRef.current
          .filter((item) => item.documentId && item.stage === 'processing')
          .map((item) => item.documentId!);

        if (activeQueueIds.length > 0) {
          const statuses: DocumentStatusItem[] = await api.getBulkDocumentStatus(activeQueueIds);
          consecutiveErrors = 0;
          if (!cancelled && Array.isArray(statuses) && statuses.length > 0) {
            const byId = new Map(statuses.map((s) => [s.id, s]));
            let anyFinished = false;

            setQueue((prev) =>
              prev.map((item) => {
                if (!item.documentId) return item;
                const st = byId.get(item.documentId);
                if (!st) return item;
                const mappedStage: BulkUploadStage =
                  st.stage === 'pending' ? 'processing' : st.stage;
                if (mappedStage === 'completed' || mappedStage === 'failed') {
                  anyFinished = true;
                }
                return {
                  ...item,
                  stage: mappedStage,
                  detailStage: st.detail_stage || mappedStage,
                  pageCount: st.page_count,
                  chunkCount: st.chunk_count,
                  error: st.error_message || item.error,
                };
              })
            );

            if (anyFinished) {
              loadDocuments();
            }
          }
        } else if (hasActiveVaultJobs) {
          await loadDocuments();
          consecutiveErrors = 0;
        }
        scheduleNext(SEQUENTIAL_POLL_INTERVAL_MS);
      } catch (e) {
        consecutiveErrors += 1;
        const backoffDelay = Math.min(
          POLL_MAX_BACKOFF_MS,
          SEQUENTIAL_POLL_INTERVAL_MS * Math.pow(2, consecutiveErrors)
        );
        console.warn(`Status polling transient error (retry in ${backoffDelay}ms):`, e);
        scheduleNext(backoffDelay);
      }
    };

    pollStatuses();
    return () => {
      cancelled = true;
      if (timerId) clearTimeout(timerId);
    };
  }, [shouldPoll, hasActiveVaultJobs, loadDocuments]);

  const addFilesToQueue = (incoming: FileList | File[]) => {
    setBatchError(null);
    const fileArray = Array.from(incoming);
    if (fileArray.length === 0) return;

    setQueue((prev) => {
      const availableSlots = MAX_BATCH_FILES - prev.length;
      if (availableSlots <= 0) {
        setBatchError(`Batch limit reached: maximum ${MAX_BATCH_FILES} files allowed per batch.`);
        return prev;
      }

      const slice = fileArray.slice(0, availableSlots);
      if (fileArray.length > availableSlots) {
        setBatchError(
          `Only ${availableSlots} more file(s) added. Maximum ${MAX_BATCH_FILES} files allowed per batch.`
        );
      }

      const existingKeys = new Set(prev.map((q) => `${q.fileName}:${q.fileSize}`));
      const newItems: QueuedUploadItem[] = [];

      for (const file of slice) {
        const key = `${file.name}:${file.size}`;
        if (existingKeys.has(key)) continue;
        existingKeys.add(key);

        const supported = isSupportedFile(file.name);
        newItems.push({
          localId: `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
          file,
          fileName: file.name,
          fileSize: file.size,
          title: deriveDefaultTitle(file.name),
          category: defaultCategory,
          academicYear: defaultYear,
          customMeta: false,
          isEditing: false,
          stage: supported ? 'pending' : 'failed',
          detailStage: supported ? 'pending' : 'failed',
          error: supported
            ? undefined
            : 'Unsupported file type. Allowed: PDF, DOCX, XLSX, CSV, TXT.',
        });
      }

      return [...prev, ...newItems];
    });
  };

  const handleDefaultCategoryChange = (newCat: string) => {
    setDefaultCategory(newCat);
    setQueue((prev) =>
      prev.map((item) =>
        item.stage === 'pending' && !item.customMeta ? { ...item, category: newCat } : item
      )
    );
  };

  const handleDefaultYearChange = (newYear: string) => {
    setDefaultYear(newYear);
    setQueue((prev) =>
      prev.map((item) =>
        item.stage === 'pending' && !item.customMeta ? { ...item, academicYear: newYear } : item
      )
    );
  };

  const updateQueueItem = (localId: string, patch: Partial<QueuedUploadItem>) => {
    setQueue((prev) =>
      prev.map((item) => (item.localId === localId ? { ...item, ...patch } : item))
    );
  };

  const removeQueueItem = (localId: string) => {
    setQueue((prev) => prev.filter((item) => item.localId !== localId));
  };

  const clearQueue = () => {
    setQueue([]);
    if (typeof window !== 'undefined') {
      localStorage.removeItem(BATCH_STORAGE_KEY);
    }
  };

  const waitForDocumentCompletion = async (documentId: string, localId: string) => {
    const deadline = Date.now() + SEQUENTIAL_MAX_WAIT_MS;
    let consecutiveErrors = 0;
    while (Date.now() < deadline) {
      const waitMs = Math.min(
        POLL_MAX_BACKOFF_MS,
        SEQUENTIAL_POLL_INTERVAL_MS * Math.pow(2, consecutiveErrors)
      );
      await new Promise((resolve) => setTimeout(resolve, waitMs));
      try {
        const statuses: DocumentStatusItem[] = await api.getBulkDocumentStatus([documentId]);
        consecutiveErrors = 0;
        const st = statuses[0];
        if (!st) continue;
        setQueue((prev) =>
          prev.map((item) =>
            item.localId === localId
              ? {
                  ...item,
                  stage: st.stage === 'pending' ? 'processing' : st.stage,
                  detailStage: st.detail_stage || st.stage,
                  pageCount: st.page_count,
                  chunkCount: st.chunk_count,
                  error: st.error_message || undefined,
                }
              : item
          )
        );
        if (st.stage === 'completed' || st.stage === 'failed') {
          return;
        }
      } catch (e) {
        // Preserve last known status on transient 502/network errors and back off
        consecutiveErrors += 1;
      }
    }
  };

  const uploadSubBatch = async (itemsToUpload: QueuedUploadItem[]): Promise<Array<{ localId: string; documentId: string }>> => {
    if (!canUpload) {
      setBatchError('Upload requires Faculty, Dept Admin, or Super Admin role. Switch your role in the Menu.');
      return [];
    }
    const uploadable = itemsToUpload.filter((i) => i.file);
    if (uploadable.length === 0) return [];

    const targetIds = new Set(uploadable.map((i) => i.localId));
    setQueue((prev) =>
      prev.map((item) =>
        targetIds.has(item.localId)
          ? { ...item, stage: 'uploading', detailStage: 'uploading', error: undefined }
          : item
      )
    );

    const formData = new FormData();
    const metadataPayload = uploadable.map((item) => ({
      title: item.title.trim() || deriveDefaultTitle(item.fileName),
      document_category: item.category,
      academic_year: item.academicYear,
      version: '1.0',
    }));

    uploadable.forEach((item) => {
      if (item.file) formData.append('files', item.file);
    });
    formData.append('metadata_json', JSON.stringify(metadataPayload));
    formData.append('default_category', defaultCategory);
    formData.append('default_academic_year', defaultYear);

    try {
      const response = await api.bulkUploadDocuments(formData);
      const queuedDocs: Array<{ localId: string; documentId: string }> = [];
      setQueue((prev) =>
        prev.map((item) => {
          const idx = uploadable.findIndex((t) => t.localId === item.localId);
          if (idx === -1) return item;
          const resItem = response.items[idx];
          if (!resItem) {
            return { ...item, stage: 'failed', detailStage: 'failed', error: 'Missing server response for file.' };
          }
          if (resItem.status === 'queued' && resItem.document_id) {
            return {
              ...item,
              documentId: resItem.document_id,
              stage: 'processing',
              detailStage: 'text_extraction',
              error: undefined,
            };
          }
          return {
            ...item,
            documentId: resItem.document_id || item.documentId,
            stage: 'failed',
            detailStage: 'failed',
            error: resItem.error || 'Rejected during upload.',
          };
        })
      );
      uploadable.forEach((item, idx) => {
        const resItem = response.items[idx];
        if (resItem?.status === 'queued' && resItem.document_id) {
          queuedDocs.push({ localId: item.localId, documentId: resItem.document_id });
        }
      });
      return queuedDocs;
    } catch (err: any) {
      setQueue((prev) =>
        prev.map((item) =>
          targetIds.has(item.localId)
            ? { ...item, stage: 'failed', detailStage: 'failed', error: err.message || 'Upload failed' }
            : item
        )
      );
      return [];
    }
  };

  const handleUploadAll = async () => {
    setBatchError(null);
    const pendingItems = queue.filter((item) => item.stage === 'pending' && item.file);
    if (pendingItems.length === 0) return;

    setIsBatchUploading(true);
    try {
      for (let i = 0; i < pendingItems.length; i += UPLOAD_SUB_BATCH_SIZE) {
        const chunk = pendingItems.slice(i, i + UPLOAD_SUB_BATCH_SIZE);
        const queued = await uploadSubBatch(chunk);
        for (const doc of queued) {
          await waitForDocumentCompletion(doc.documentId, doc.localId);
        }
        await loadDocuments();
      }
    } finally {
      setIsBatchUploading(false);
    }
  };

  const handleRetryQueueItem = async (item: QueuedUploadItem) => {
    if (!isSupportedFile(item.fileName)) return;

    if (item.documentId && !(item.error || '').toLowerCase().includes('duplicate')) {
      updateQueueItem(item.localId, { stage: 'processing', detailStage: 'pending', error: undefined });
      try {
        await api.retryDocument(item.documentId);
      } catch (err: any) {
        updateQueueItem(item.localId, {
          stage: 'failed',
          detailStage: 'failed',
          error: err.message || 'Retry failed',
        });
      }
    } else if (item.file) {
      await uploadSubBatch([{ ...item, stage: 'pending', error: undefined }]);
    }
  };

  const handleRetryAllFailed = async () => {
    const failedRetryable = queue.filter(
      (i) =>
        i.stage === 'failed' &&
        isSupportedFile(i.fileName) &&
        !(i.error || '').toLowerCase().includes('duplicate')
    );
    if (failedRetryable.length === 0) return;

    setIsBatchUploading(true);
    try {
      const serverDocIds = failedRetryable
        .filter((i) => i.documentId)
        .map((i) => i.documentId!);
      const clientRetryFiles = failedRetryable.filter((i) => !i.documentId && i.file);

      if (serverDocIds.length > 0) {
        setQueue((prev) =>
          prev.map((item) =>
            item.documentId && serverDocIds.includes(item.documentId)
              ? { ...item, stage: 'processing', detailStage: 'pending', error: undefined }
              : item
          )
        );
        await api.bulkRetryDocuments(serverDocIds);
      }

      for (let i = 0; i < clientRetryFiles.length; i += UPLOAD_SUB_BATCH_SIZE) {
        await uploadSubBatch(clientRetryFiles.slice(i, i + UPLOAD_SUB_BATCH_SIZE));
      }
    } catch (err: any) {
      setBatchError(err.message || 'Failed to retry documents.');
    } finally {
      setIsBatchUploading(false);
    }
  };

  const handleRetryVaultDoc = async (docId: string) => {
    try {
      await api.retryDocument(docId);
      setDocuments((prev) =>
        prev.map((d) =>
          d.id === docId ? { ...d, processing_status: 'uploaded', error_message: undefined } : d
        )
      );
    } catch (e) {
      console.error(e);
    }
  };

  const handleDelete = async (docId: string) => {
    if (!confirm('Are you sure you want to remove this document and its vector chunks?')) return;
    try {
      await api.deleteDocument(docId);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
      setQueue((prev) => prev.filter((q) => q.documentId !== docId));
    } catch (e) {
      console.error(e);
    }
  };

  const filteredDocs = documents.filter((doc) => {
    const matchesSearch =
      doc.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      doc.filename.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesCategory =
      selectedCategory === 'all' || doc.document_category === selectedCategory;
    return matchesSearch && matchesCategory;
  });

  // Batch Progress Calculations
  const totalCount = queue.length;
  const pendingCount = queue.filter((i) => i.stage === 'pending').length;
  const uploadingCount = queue.filter((i) => i.stage === 'uploading').length;
  const processingCount = queue.filter((i) => i.stage === 'processing').length;
  const completedCount = queue.filter((i) => i.stage === 'completed').length;
  const failedCount = queue.filter((i) => i.stage === 'failed').length;
  const retryableFailedCount = queue.filter(
    (i) =>
      i.stage === 'failed' &&
      isSupportedFile(i.fileName) &&
      !(i.error || '').toLowerCase().includes('duplicate') &&
      (Boolean(i.documentId) || Boolean(i.file))
  ).length;
  const overallProgressPercent =
    totalCount === 0
      ? 0
      : Math.round(
          ((completedCount + failedCount + processingCount * 0.65 + uploadingCount * 0.35) /
            totalCount) *
            100
        );

  const getQueueStageBadge = (item: QueuedUploadItem) => {
    switch (item.stage) {
      case 'pending':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#191919] text-[#B8B8B8] border border-[#303030]">
            <Clock className="h-2.5 w-2.5" /> Pending
          </span>
        );
      case 'uploading':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#FFD700]/15 text-[#FFD700] border border-[#FFD700]/30">
            <Loader2 className="h-2.5 w-2.5 animate-spin" /> Uploading
          </span>
        );
      case 'processing': {
        const subLabel = item.detailStage ? DETAIL_STAGE_LABELS[item.detailStage] || 'Processing' : 'Processing';
        return (
          <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#FFD700]/15 text-[#FFE44D] border border-[#FFD700]/40">
            <Loader2 className="h-2.5 w-2.5 animate-spin" /> {subLabel}
          </span>
        );
      }
      case 'completed':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
            <CheckCircle className="h-2.5 w-2.5" /> Completed
          </span>
        );
      case 'failed':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-300 border border-rose-500/30">
            <AlertCircle className="h-2.5 w-2.5" /> Failed
          </span>
        );
    }
  };

  const getStageProgressWidth = (stage: BulkUploadStage) => {
    switch (stage) {
      case 'pending':
        return '0%';
      case 'uploading':
        return '35%';
      case 'processing':
        return '70%';
      case 'completed':
      case 'failed':
        return '100%';
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'indexed':
        return (
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-300 bg-emerald-500/15 px-2 py-0.5 rounded-full border border-emerald-500/30">
            <CheckCircle className="h-3 w-3" /> Completed
          </span>
        );
      case 'processing':
        return (
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#FFD700] bg-[#FFD700]/15 px-2 py-0.5 rounded-full border border-[#FFD700]/40 animate-pulse">
            <Clock className="h-3 w-3" /> Processing
          </span>
        );
      case 'failed':
        return (
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-rose-300 bg-rose-500/15 px-2 py-0.5 rounded-full border border-rose-500/30">
            <AlertCircle className="h-3 w-3" /> Failed
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#B8B8B8] bg-[#191919] border border-[#303030] px-2 py-0.5 rounded-full">
            Pending
          </span>
        );
    }
  };

  return (
    <div className="flex-1 bg-[#000000] text-[#F5F5F5]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full">
        {/* Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-6 border-b border-[#303030]">
          <div>
            <h1 className="text-2xl font-bold text-[#F5F5F5] tracking-tight flex items-center gap-2">
              <BookOpen className="h-6 w-6 text-[#FFD700]" />
              Institutional Knowledge Vault
            </h1>
            <p className="text-xs sm:text-sm text-[#B8B8B8] mt-1">
              Browse, inspect, and bulk-ingest approved college regulations, examination criteria, and circulars.
            </p>
          </div>

          {canUpload && (
            <button
              onClick={() => setShowUploadModal(true)}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-sm bg-[#FFD700] text-[#000000] font-semibold text-xs hover:bg-[#FFE44D] transition"
            >
              <Upload className="h-4 w-4" />
              Bulk Upload & Ingest {processingCount > 0 ? `(${processingCount} running)` : ''}
            </button>
          )}
        </div>

        {/* Filter and Search Bar */}
        <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2 text-[#858585]" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search by title or filename..."
              className="w-full pl-9 pr-4 py-2 rounded-sm border border-[#303030] text-xs text-[#F5F5F5] placeholder-[#858585] focus:outline-none focus:ring-1 focus:ring-[#FFD700] focus:border-[#FFD700] bg-[#191919]"
            />
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto overflow-x-auto">
            {[
              { id: 'all', label: 'All Categories' },
              { id: 'academic_regulations', label: 'Academic Regulations' },
              { id: 'placements', label: 'Placements' },
              { id: 'examination', label: 'Examination' },
              { id: 'circulars', label: 'Circulars' },
            ].map((cat) => (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                className={`px-3 py-1.5 rounded-sm text-xs font-medium whitespace-nowrap transition ${
                  selectedCategory === cat.id
                    ? 'bg-[#FFD700] text-[#000000] font-semibold'
                    : 'bg-[#191919] border border-[#303030] text-[#B8B8B8] hover:border-[#FFE44D]/60 hover:text-[#FFE44D]'
                }`}
              >
                {cat.label}
              </button>
            ))}
          </div>
        </div>

        {/* Documents Grid */}
        <div className="mt-6">
          {isLoading && documents.length === 0 ? (
            <div className="p-12 text-center text-xs text-[#858585]">Loading documents...</div>
          ) : filteredDocs.length === 0 ? (
            <div className="p-12 text-center bg-[#111111] rounded-sm border border-[#303030]">
              <BookOpen className="h-8 w-8 text-[#858585] mx-auto mb-2" />
              <h3 className="text-sm font-semibold text-[#F5F5F5]">No documents found</h3>
              <p className="text-xs text-[#B8B8B8] mt-1">
                Upload college documents to index them into the vector store.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {filteredDocs.map((doc) => (
                <div
                  key={doc.id}
                  className="p-5 rounded-sm bg-[#111111] border border-[#303030] hover:border-[#FFE44D]/60 transition flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between mb-3">
                      {getStatusIcon(doc.processing_status)}
                      <span className="text-[10px] font-mono text-[#858585] uppercase">
                        {doc.file_type.toUpperCase()} • v{doc.version}
                      </span>
                    </div>

                    <h3 className="font-bold text-sm text-[#F5F5F5] leading-snug">{doc.title}</h3>
                    <div className="text-[11px] text-[#858585] font-mono mt-1 truncate">
                      {doc.filename}
                    </div>
                    {doc.processing_status === 'failed' && doc.error_message && (
                      <div className="mt-2 p-2 rounded-sm bg-rose-500/10 border border-rose-500/30 text-rose-300 text-[11px]">
                        {doc.error_message}
                      </div>
                    )}

                    <div className="mt-4 pt-3 border-t border-[#303030] grid grid-cols-2 gap-2 text-xs text-[#B8B8B8]">
                      <div>
                        <span className="text-[10px] text-[#858585] block uppercase">Pages</span>
                        <span className="font-semibold text-[#F5F5F5]">{doc.page_count} pages</span>
                      </div>
                      <div>
                        <span className="text-[10px] text-[#858585] block uppercase">Chunks</span>
                        <span className="font-semibold text-[#F5F5F5]">{doc.chunk_count} vectors</span>
                      </div>
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-[#303030] flex items-center justify-between">
                    <span className="text-[11px] text-[#858585]">AY: {doc.academic_year}</span>
                    <div className="flex items-center gap-1.5">
                      {doc.processing_status === 'failed' && (
                        <button
                          onClick={() => handleRetryVaultDoc(doc.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-sm bg-[#FFD700]/15 text-[#FFD700] hover:bg-[#FFD700]/25 border border-[#FFD700]/30 text-[11px] font-medium transition"
                          title="Retry ingestion"
                        >
                          <RotateCcw className="h-3 w-3" /> Retry
                        </button>
                      )}
                      <button
                        onClick={() => handleDelete(doc.id)}
                        className="p-1 text-[#858585] hover:text-rose-400 rounded transition"
                        title="Delete document"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Bulk Upload & Ingestion Modal */}
      {showUploadModal && (
        <div className="fixed inset-0 bg-black/75 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#111111] rounded-sm max-w-3xl w-full max-h-[90vh] flex flex-col shadow-2xl border border-[#303030] overflow-hidden">
            {/* Modal Header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-[#303030] bg-[#0B0B0B]">
              <div>
                <h2 className="text-sm font-bold text-[#F5F5F5] flex items-center gap-2">
                  <Files className="h-4 w-4 text-[#FFD700]" />
                  Bulk Document Upload & Vector Ingestion
                </h2>
                <p className="text-[11px] text-[#B8B8B8] mt-0.5">
                  Select or drag-and-drop up to {MAX_BATCH_FILES} files (PDF, DOCX, XLSX, CSV, TXT).
                </p>
              </div>
              <button
                onClick={() => setShowUploadModal(false)}
                className="p-1.5 rounded-sm text-[#858585] hover:text-[#F5F5F5] hover:bg-[#191919] transition"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6 overflow-y-auto custom-scrollbar space-y-5 flex-1">
              {batchError && (
                <div className="p-3 rounded-sm bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{batchError}</span>
                </div>
              )}

              {/* Default Batch Metadata */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3.5 rounded-sm bg-[#191919] border border-[#303030]">
                <div>
                  <label className="block text-[11px] font-semibold text-[#B8B8B8] mb-1">
                    Default Category
                  </label>
                  <select
                    value={defaultCategory}
                    onChange={(e) => handleDefaultCategoryChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-sm border border-[#303030] text-xs text-[#F5F5F5] focus:ring-1 focus:ring-[#FFD700] focus:border-[#FFD700] focus:outline-none bg-[#000000]"
                  >
                    {CATEGORY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-[#B8B8B8] mb-1">
                    Default Academic Year
                  </label>
                  <input
                    type="text"
                    value={defaultYear}
                    onChange={(e) => handleDefaultYearChange(e.target.value)}
                    placeholder="2025-2026"
                    className="w-full px-3 py-2 rounded-sm border border-[#303030] text-xs text-[#F5F5F5] placeholder-[#858585] focus:ring-1 focus:ring-[#FFD700] focus:border-[#FFD700] focus:outline-none bg-[#000000]"
                  />
                </div>
              </div>

              {/* Drag and Drop Zone */}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  if (e.dataTransfer.files) {
                    addFilesToQueue(e.dataTransfer.files);
                  }
                }}
                onClick={() => fileInputRef.current?.click()}
                className={`border-2 border-dashed rounded-sm p-6 text-center cursor-pointer transition ${
                  isDragging
                    ? 'border-[#FFD700] bg-[#FFD700]/10'
                    : 'border-[#303030] bg-[#191919] hover:border-[#FFE44D]/60'
                }`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.docx,.doc,.xlsx,.xls,.csv,.txt"
                  onChange={(e) => {
                    if (e.target.files) {
                      addFilesToQueue(e.target.files);
                    }
                    e.target.value = '';
                  }}
                  className="hidden"
                />
                <Upload className="h-8 w-8 text-[#FFD700] mx-auto mb-2" />
                <div className="text-xs font-semibold text-[#F5F5F5]">
                  Drag & drop documents here, or <span className="text-[#FFD700] underline">browse files</span>
                </div>
                <div className="text-[11px] text-[#858585] mt-1">
                  Supported: PDF, DOCX, XLSX, CSV, TXT • {queue.length} / {MAX_BATCH_FILES} files selected
                </div>
              </div>

              {/* Overall Batch Progress Bar */}
              {totalCount > 0 && (
                <div className="p-3.5 rounded-sm bg-[#191919] border border-[#303030] space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-bold text-[#F5F5F5]">
                      Overall Batch Progress ({completedCount}/{totalCount} completed)
                    </span>
                    <span className="font-mono font-semibold text-[#FFD700]">
                      {overallProgressPercent}%
                    </span>
                  </div>
                  <div className="w-full h-2 bg-[#000000] rounded-full overflow-hidden">
                    <div
                      className="h-full bg-[#FFD700] transition-all duration-300"
                      style={{ width: `${overallProgressPercent}%` }}
                    />
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#858585]">
                    <span>Pending: <strong className="text-[#B8B8B8]">{pendingCount}</strong></span>
                    <span>Uploading: <strong className="text-[#FFD700]">{uploadingCount}</strong></span>
                    <span>Processing: <strong className="text-[#FFE44D]">{processingCount}</strong></span>
                    <span>Completed: <strong className="text-emerald-400">{completedCount}</strong></span>
                    <span>Failed: <strong className="text-rose-400">{failedCount}</strong></span>
                  </div>
                </div>
              )}

              {/* Selected Documents List */}
              {queue.length > 0 && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-[#B8B8B8] uppercase tracking-wider">
                      Queued Documents ({queue.length})
                    </span>
                    {!isBatchUploading && (
                      <button
                        type="button"
                        onClick={clearQueue}
                        className="text-[11px] text-[#858585] hover:text-rose-400 font-medium"
                      >
                        Clear Queue
                      </button>
                    )}
                  </div>

                  <div className="space-y-2 max-h-72 overflow-y-auto custom-scrollbar pr-1">
                    {queue.map((item) => (
                      <div
                        key={item.localId}
                        className="p-3 rounded-sm border border-[#303030] bg-[#191919] space-y-2"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex items-start gap-2.5 min-w-0 flex-1">
                            <FileText className="h-4 w-4 text-[#FFD700] shrink-0 mt-0.5" />
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="text-xs font-semibold text-[#F5F5F5] truncate">
                                  {item.title}
                                </span>
                                {getQueueStageBadge(item)}
                              </div>
                              <div className="text-[11px] text-[#858585] font-mono truncate mt-0.5">
                                {item.fileName} • {formatFileSize(item.fileSize)} •{' '}
                                {CATEGORY_OPTIONS.find((c) => c.value === item.category)?.label ||
                                  item.category}{' '}
                                • AY {item.academicYear}
                                {item.stage === 'completed' && item.chunkCount !== undefined
                                  ? ` • ${item.pageCount || 1}p / ${item.chunkCount} chunks`
                                  : ''}
                              </div>
                              {item.error && (
                                <div className="text-[11px] text-rose-400 mt-1">{item.error}</div>
                              )}
                            </div>
                          </div>

                          {/* Row Actions */}
                          <div className="flex items-center gap-1 shrink-0">
                            {item.stage === 'pending' && (
                              <button
                                type="button"
                                onClick={() =>
                                  updateQueueItem(item.localId, { isEditing: !item.isEditing })
                                }
                                className="p-1.5 rounded-sm text-[#858585] hover:text-[#FFD700] hover:bg-[#111111] transition"
                                title="Edit metadata"
                              >
                                {item.isEditing ? (
                                  <Check className="h-3.5 w-3.5 text-emerald-400" />
                                ) : (
                                  <Edit3 className="h-3.5 w-3.5" />
                                )}
                              </button>
                            )}
                            {item.stage === 'failed' &&
                              isSupportedFile(item.fileName) &&
                              !(item.error || '').toLowerCase().includes('duplicate') &&
                              (Boolean(item.documentId) || Boolean(item.file)) && (
                                <button
                                  type="button"
                                  onClick={() => handleRetryQueueItem(item)}
                                  className="inline-flex items-center gap-1 px-2 py-1 rounded-sm bg-[#FFD700]/15 text-[#FFD700] hover:bg-[#FFD700]/25 text-[11px] font-medium transition"
                                >
                                  <RotateCcw className="h-3 w-3" /> Retry
                                </button>
                              )}
                            {(item.stage === 'pending' ||
                              item.stage === 'failed' ||
                              item.stage === 'completed') && (
                              <button
                                type="button"
                                onClick={() => removeQueueItem(item.localId)}
                                className="p-1.5 rounded-sm text-[#858585] hover:text-rose-400 hover:bg-[#111111] transition"
                                title="Remove from queue"
                              >
                                <X className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        </div>

                        {/* Individual Progress Bar */}
                        <div className="w-full h-1.5 bg-[#000000] rounded-full overflow-hidden">
                          <div
                            className={`h-full transition-all duration-300 ${
                              item.stage === 'failed'
                                ? 'bg-rose-500'
                                : item.stage === 'completed'
                                ? 'bg-emerald-500'
                                : 'bg-[#FFD700]'
                            }`}
                            style={{ width: getStageProgressWidth(item.stage) }}
                          />
                        </div>

                        {/* Inline Metadata Editor */}
                        {item.isEditing && item.stage === 'pending' && (
                          <div className="pt-2 border-t border-[#303030] grid grid-cols-1 sm:grid-cols-3 gap-2">
                            <input
                              type="text"
                              value={item.title}
                              onChange={(e) =>
                                updateQueueItem(item.localId, {
                                  title: e.target.value,
                                  customMeta: true,
                                })
                              }
                              placeholder="Document Title"
                              className="px-2.5 py-1.5 rounded-sm border border-[#303030] bg-[#000000] text-xs text-[#F5F5F5] focus:ring-1 focus:ring-[#FFD700] focus:outline-none"
                            />
                            <select
                              value={item.category}
                              onChange={(e) =>
                                updateQueueItem(item.localId, {
                                  category: e.target.value,
                                  customMeta: true,
                                })
                              }
                              className="px-2.5 py-1.5 rounded-sm border border-[#303030] text-xs text-[#F5F5F5] focus:ring-1 focus:ring-[#FFD700] focus:outline-none bg-[#000000]"
                            >
                              {CATEGORY_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                            <input
                              type="text"
                              value={item.academicYear}
                              onChange={(e) =>
                                updateQueueItem(item.localId, {
                                  academicYear: e.target.value,
                                  customMeta: true,
                                })
                              }
                              placeholder="2025-2026"
                              className="px-2.5 py-1.5 rounded-sm border border-[#303030] bg-[#000000] text-xs text-[#F5F5F5] focus:ring-1 focus:ring-[#FFD700] focus:outline-none"
                            />
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="px-6 py-4 border-t border-[#303030] bg-[#0B0B0B] flex flex-wrap items-center justify-between gap-2">
              <div className="text-[11px] text-[#858585]">
                {processingCount > 0
                  ? `Indexing ${processingCount} document(s) in background...`
                  : completedCount > 0
                  ? `${completedCount} document(s) indexed and searchable in RAG Chat.`
                  : 'Ready to upload and index documents.'}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowUploadModal(false)}
                  className="px-4 py-2 rounded-sm text-xs font-medium text-[#B8B8B8] hover:bg-[#191919] hover:text-[#F5F5F5] transition"
                >
                  Close
                </button>

                {retryableFailedCount > 0 && (
                  <button
                    type="button"
                    disabled={isBatchUploading}
                    onClick={handleRetryAllFailed}
                    className="px-4 py-2 rounded-sm text-xs font-semibold bg-[#191919] border border-[#FFD700]/40 text-[#FFD700] hover:bg-[#FFD700]/15 disabled:opacity-50 flex items-center gap-1.5 transition"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Retry Failed ({retryableFailedCount})
                  </button>
                )}

                <button
                  type="button"
                  disabled={isBatchUploading || pendingCount === 0}
                  onClick={handleUploadAll}
                  className="px-4 py-2 rounded-sm text-xs font-semibold bg-[#FFD700] text-[#000000] hover:bg-[#FFE44D] disabled:opacity-50 flex items-center gap-1.5 transition"
                >
                  {isBatchUploading ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Uploading Batch...
                    </>
                  ) : (
                    <>
                      <Upload className="h-3.5 w-3.5" />
                      Upload & Ingest All ({pendingCount})
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
