'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  FileCheck,
  FileText,
  History,
  Loader2,
  MessageSquarePlus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Upload,
  XCircle,
} from 'lucide-react';
import { api } from '@/lib/api';
import { KnowledgeGapItem, KnowledgeGapStatus } from '@/types';

const STATUS_BADGE: Record<KnowledgeGapStatus, { label: string; cls: string }> = {
  pending: {
    label: 'Pending',
    cls: 'bg-[#FFD700]/15 text-[#FFD700] border-[#FFD700]/40',
  },
  under_review: {
    label: 'Under Review',
    cls: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
  },
  document_uploaded: {
    label: 'Document Uploaded',
    cls: 'bg-purple-500/15 text-purple-300 border-purple-500/40',
  },
  resolved: {
    label: 'Resolved',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  },
  rejected: {
    label: 'Rejected',
    cls: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
  },
};

export default function KnowledgeGapDetailPage() {
  const params = useParams();
  const gapId = String(params?.id || '');

  const [gap, setGap] = useState<KnowledgeGapItem | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // Admin note state
  const [noteInput, setNoteInput] = useState('');

  // Upload document state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docTitle, setDocTitle] = useState('');
  const [docCategory, setDocCategory] = useState('General');
  const [academicYear, setAcademicYear] = useState('2025-26');
  const [docVersion, setDocVersion] = useState('1.0');

  // Resolve / Reject confirmation modals
  const [showResolveModal, setShowResolveModal] = useState(false);
  const [resolutionNotes, setResolutionNotes] = useState('');
  const [showRejectModal, setShowRejectModal] = useState(false);
  const [rejectionReason, setRejectionReason] = useState('');

  const loadDetail = useCallback(async (silent = false) => {
    if (!gapId) return;
    if (!silent) setIsLoading(true);
    setError(null);
    try {
      const data: KnowledgeGapItem = await api.getKnowledgeGapDetail(gapId);
      setGap(data);
      if (!docCategory || docCategory === 'General') {
        if (data.detected_topic && data.detected_topic !== 'General') {
          setDocCategory(data.detected_topic);
        }
      }
    } catch (err: any) {
      setError(err?.message || 'Failed to load knowledge gap details.');
    } finally {
      if (!silent) setIsLoading(false);
    }
  }, [gapId]);

  useEffect(() => {
    loadDetail(false);
  }, [loadDetail]);

  // Poll document ingestion status while processing
  useEffect(() => {
    const procStatus = gap?.document?.processing_status;
    if (!procStatus || !['uploaded', 'processing', 'retryable'].includes(procStatus)) {
      return;
    }
    const timer = setInterval(() => {
      loadDetail(true);
    }, 3000);
    return () => clearInterval(timer);
  }, [gap?.document?.processing_status, loadDetail]);

  const handleMarkUnderReview = async () => {
    if (!gap) return;
    setBusyAction('review');
    setActionBanner(null);
    try {
      const updated = await api.updateKnowledgeGapStatus(gap.id, 'under_review', 'Marked under review by admin.');
      setGap(updated);
      setActionBanner({ type: 'success', text: 'Status updated to Under Review.' });
    } catch (err: any) {
      setActionBanner({ type: 'error', text: err?.message || 'Failed to update status.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gap || !noteInput.trim()) return;
    setBusyAction('note');
    setActionBanner(null);
    try {
      const updated = await api.addKnowledgeGapNote(gap.id, noteInput.trim());
      setGap(updated);
      setNoteInput('');
      setActionBanner({ type: 'success', text: 'Admin note added.' });
    } catch (err: any) {
      setActionBanner({ type: 'error', text: err?.message || 'Failed to add note.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleUploadDocument = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gap || !selectedFile) return;
    setBusyAction('upload');
    setActionBanner(null);
    try {
      const formData = new FormData();
      formData.append('file', selectedFile);
      if (docTitle.trim()) formData.append('title', docTitle.trim());
      formData.append('document_category', docCategory || 'General');
      formData.append('academic_year', academicYear || '2025-26');
      formData.append('version', docVersion || '1.0');
      if (gap.department_id) formData.append('department_id', gap.department_id);

      const updated = await api.uploadKnowledgeGapDocument(gap.id, formData);
      setGap(updated);
      setSelectedFile(null);
      setDocTitle('');
      setActionBanner({
        type: 'success',
        text: 'Official document uploaded and queued for chunking & embedding.',
      });
    } catch (err: any) {
      setActionBanner({ type: 'error', text: err?.message || 'Document upload failed.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleVerifyRelevance = async () => {
    if (!gap) return;
    setBusyAction('verify');
    setActionBanner(null);
    try {
      const updated = await api.verifyKnowledgeGap(gap.id);
      setGap(updated);
      if (updated.verification_result?.verified) {
        setActionBanner({
          type: 'success',
          text: 'Document relevance verified! Retrieved chunks and verification agent confirmed coverage.',
        });
      } else {
        setActionBanner({
          type: 'error',
          text: updated.verification_result?.reason || 'Verification did not find sufficient evidence in the uploaded document.',
        });
      }
    } catch (err: any) {
      setActionBanner({ type: 'error', text: err?.message || 'Verification failed.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleResolveConfirm = async () => {
    if (!gap) return;
    setBusyAction('resolve');
    setActionBanner(null);
    try {
      const updated = await api.resolveKnowledgeGap(gap.id, resolutionNotes.trim() || undefined);
      setGap(updated);
      setShowResolveModal(false);
      setResolutionNotes('');
      setActionBanner({ type: 'success', text: 'Knowledge gap marked as Resolved.' });
    } catch (err: any) {
      setActionBanner({ type: 'error', text: err?.message || 'Failed to resolve knowledge gap.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRejectConfirm = async () => {
    if (!gap || !rejectionReason.trim()) return;
    setBusyAction('reject');
    setActionBanner(null);
    try {
      const updated = await api.rejectKnowledgeGap(gap.id, rejectionReason.trim());
      setGap(updated);
      setShowRejectModal(false);
      setRejectionReason('');
      setActionBanner({ type: 'success', text: 'Knowledge gap rejected with reason.' });
    } catch (err: any) {
      setActionBanner({ type: 'error', text: err?.message || 'Failed to reject knowledge gap.' });
    } finally {
      setBusyAction(null);
    }
  };

  const formatTimestamp = (iso?: string | null) => {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '—';
    return d.toLocaleString();
  };

  if (isLoading) {
    return (
      <div className="flex-1 bg-[#000000] text-[#F5F5F5] flex items-center justify-center p-12 text-xs text-[#858585]">
        <Loader2 className="h-4 w-4 animate-spin mr-2 text-[#FFD700]" />
        Loading knowledge gap details...
      </div>
    );
  }

  if (error || !gap) {
    return (
      <div className="flex-1 bg-[#000000] text-[#F5F5F5]">
        <div className="max-w-4xl mx-auto px-4 py-12 space-y-4">
          <Link
            href="/admin/knowledge-gaps"
            className="inline-flex items-center gap-1.5 text-xs text-[#FFD700] hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Knowledge Gap Queue
          </Link>
          <div className="p-6 rounded-sm bg-rose-950/30 border border-rose-500/40 text-sm text-rose-200">
            {error || 'Knowledge gap not found.'}
          </div>
        </div>
      </div>
    );
  }

  const badge = STATUS_BADGE[gap.status] || STATUS_BADGE.pending;
  const isDocIndexed = gap.document?.processing_status === 'indexed';
  const isVerified = gap.verification_result?.verified === true;
  const isClosed = gap.status === 'resolved' || gap.status === 'rejected';

  return (
    <div className="flex-1 bg-[#000000] text-[#F5F5F5]">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {/* Breadcrumb & Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-[#303030]">
          <div className="space-y-1.5">
            <Link
              href="/admin/knowledge-gaps"
              className="inline-flex items-center gap-1.5 text-xs text-[#858585] hover:text-[#FFD700] transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Knowledge Gap Queue
            </Link>
            <div className="flex flex-wrap items-center gap-3">
              <span className={`inline-flex items-center px-2.5 py-0.5 rounded-sm border text-xs font-semibold ${badge.cls}`}>
                {badge.label}
              </span>
              <span className="px-2.5 py-0.5 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#E0E0E0]">
                Topic: {gap.detected_topic || 'General'}
              </span>
              <span className="px-2.5 py-0.5 rounded-sm bg-[#FFD700]/10 border border-[#FFD700]/30 text-xs font-bold text-[#FFD700]">
                {gap.occurrence_count} Student Request{gap.occurrence_count === 1 ? '' : 's'}
              </span>
            </div>
            <h1 className="text-xl sm:text-2xl font-bold text-[#F5F5F5] pt-1">
              {gap.query}
            </h1>
          </div>

          <button
            type="button"
            onClick={() => loadDetail(false)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-sm bg-[#191919] border border-[#303030] text-xs font-semibold text-[#F5F5F5] hover:border-[#FFD700]/60 self-start"
          >
            <RefreshCw className="h-3.5 w-3.5 text-[#FFD700]" />
            Refresh
          </button>
        </div>

        {/* Action Feedback Banner */}
        {actionBanner && (
          <div
            className={`p-3.5 rounded-sm border text-xs flex items-center gap-2 ${
              actionBanner.type === 'success'
                ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-200'
                : 'bg-rose-950/40 border-rose-500/40 text-rose-200'
            }`}
          >
            {actionBanner.type === 'success' ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
            ) : (
              <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
            )}
            <span>{actionBanner.text}</span>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left 2 Columns: Details, Upload, Verification */}
          <div className="lg:col-span-2 space-y-6">
            {/* Request Context & Variations */}
            <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
              <h2 className="text-sm font-semibold text-[#F5F5F5] flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-[#FFD700]" />
                Request Metadata &amp; Variations
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-sm bg-[#191919] border border-[#2B2B2B]">
                  <span className="text-[#858585] block">Normalized Query</span>
                  <span className="text-[#E0E0E0] font-mono break-words">{gap.normalized_query}</span>
                </div>
                <div className="p-3 rounded-sm bg-[#191919] border border-[#2B2B2B]">
                  <span className="text-[#858585] block">First Reported / Last Asked</span>
                  <span className="text-[#E0E0E0]">
                    {formatTimestamp(gap.created_at)} · Updated {formatTimestamp(gap.updated_at)}
                  </span>
                </div>
                <div className="p-3 rounded-sm bg-[#191919] border border-[#2B2B2B]">
                  <span className="text-[#858585] block">Department</span>
                  <span className="text-[#E0E0E0]">{gap.department_name || 'Institution-wide'}</span>
                </div>
                <div className="p-3 rounded-sm bg-[#191919] border border-[#2B2B2B]">
                  <span className="text-[#858585] block">Missing Detail</span>
                  <span className="text-[#E0E0E0]">{gap.missing_detail || 'Insufficient verified institutional evidence.'}</span>
                </div>
              </div>

              {gap.question_variations && gap.question_variations.length > 0 && (
                <div className="space-y-2 pt-1">
                  <span className="text-xs font-medium text-[#B8B8B8]">
                    Grouped Student Phrasings ({gap.question_variations.length})
                  </span>
                  <ul className="space-y-1.5">
                    {gap.question_variations.map((v, idx) => (
                      <li
                        key={idx}
                        className="px-3 py-2 rounded-sm bg-[#0A0A0A] border border-[#2A2A2A] text-xs text-[#D5D5D5]"
                      >
                        &ldquo;{v}&rdquo;
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {gap.status === 'resolved' && gap.resolution_notes && (
                <div className="p-3 rounded-sm bg-emerald-950/30 border border-emerald-500/30 text-xs text-emerald-200">
                  <strong>Resolution Notes:</strong> {gap.resolution_notes}
                </div>
              )}
              {gap.status === 'rejected' && gap.rejection_reason && (
                <div className="p-3 rounded-sm bg-rose-950/30 border border-rose-500/30 text-xs text-rose-200">
                  <strong>Rejection Reason:</strong> {gap.rejection_reason}
                </div>
              )}
            </div>

            {/* Step 1: Upload Official Document */}
            <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#F5F5F5] flex items-center gap-2">
                  <Upload className="h-4 w-4 text-[#FFD700]" />
                  Upload Official Institutional Document (PDF, DOCX, TXT)
                </h2>
                {gap.document && (
                  <span className="text-[11px] px-2 py-0.5 rounded-sm bg-[#191919] border border-[#303030] text-[#E0E0E0]">
                    Ingestion: <strong className="text-[#FFD700]">{gap.document.processing_status}</strong>
                    {typeof gap.document.chunk_count === 'number' ? ` (${gap.document.chunk_count} chunks)` : ''}
                  </span>
                )}
              </div>

              {gap.document && (
                <div className="p-3.5 rounded-sm bg-[#191919] border border-[#303030] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-[#FFD700] shrink-0" />
                    <div>
                      <p className="font-medium text-[#F5F5F5]">{gap.document.title}</p>
                      <p className="text-[11px] text-[#858585]">
                        {gap.document.file_name} · {gap.document.file_type.toUpperCase()}
                      </p>
                    </div>
                  </div>
                  {['uploaded', 'processing', 'retryable'].includes(gap.document.processing_status) && (
                    <span className="inline-flex items-center gap-1.5 text-amber-300 text-[11px]">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Chunking &amp; generating embeddings...
                    </span>
                  )}
                  {gap.document.processing_status === 'failed' && (
                    <span className="text-rose-400 text-[11px]">
                      Failed: {gap.document.error_message || 'Processing error'}
                    </span>
                  )}
                </div>
              )}

              {!isClosed && (
                <form onSubmit={handleUploadDocument} className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] text-[#858585] mb-1">Document Title</label>
                      <input
                        type="text"
                        value={docTitle}
                        onChange={(e) => setDocTitle(e.target.value)}
                        placeholder="e.g., BMSIT Attendance Policy 2025-26"
                        className="w-full px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-[#FFD700]"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-[#858585] mb-1">Category</label>
                      <input
                        type="text"
                        value={docCategory}
                        onChange={(e) => setDocCategory(e.target.value)}
                        className="w-full px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-[#FFD700]"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-[#858585] mb-1">Academic Year</label>
                      <input
                        type="text"
                        value={academicYear}
                        onChange={(e) => setAcademicYear(e.target.value)}
                        className="w-full px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-[#FFD700]"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-[#858585] mb-1">Version</label>
                      <input
                        type="text"
                        value={docVersion}
                        onChange={(e) => setDocVersion(e.target.value)}
                        className="w-full px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-[#FFD700]"
                      />
                    </div>
                  </div>

                  <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
                    <input
                      type="file"
                      accept=".pdf,.docx,.txt"
                      onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                      className="flex-1 text-xs text-[#B8B8B8] file:mr-3 file:py-2 file:px-3 file:rounded-sm file:border file:border-[#303030] file:bg-[#191919] file:text-xs file:font-semibold file:text-[#FFD700] hover:file:border-[#FFD700]"
                    />
                    <button
                      type="submit"
                      disabled={!selectedFile || busyAction === 'upload'}
                      className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-sm bg-[#FFD700] text-[#000000] text-xs font-semibold hover:bg-[#FFE44D] disabled:opacity-40 transition"
                    >
                      {busyAction === 'upload' ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Upload className="h-3.5 w-3.5" />
                      )}
                      Upload &amp; Index
                    </button>
                  </div>
                </form>
              )}
            </div>

            {/* Step 2: Relevance Verification */}
            <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-[#F5F5F5] flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-[#FFD700]" />
                    Document Relevance Verification
                  </h2>
                  <p className="text-xs text-[#858585] mt-0.5">
                    Runs hybrid retrieval, evidence selection, and verification agent checks to confirm the uploaded document actually answers this question.
                  </p>
                </div>

                {!isClosed && (
                  <button
                    type="button"
                    disabled={!isDocIndexed || busyAction === 'verify'}
                    onClick={handleVerifyRelevance}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-sm bg-[#191919] border border-[#FFD700]/60 text-xs font-semibold text-[#FFD700] hover:bg-[#FFD700]/10 disabled:opacity-40 shrink-0"
                  >
                    {busyAction === 'verify' ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <FileCheck className="h-3.5 w-3.5" />
                    )}
                    Verify Relevance
                  </button>
                )}
              </div>

              {gap.verification_result ? (
                <div
                  className={`p-4 rounded-sm border space-y-3 text-xs ${
                    gap.verification_result.verified
                      ? 'bg-emerald-950/25 border-emerald-500/40'
                      : 'bg-amber-950/25 border-amber-500/40'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold flex items-center gap-1.5">
                      {gap.verification_result.verified ? (
                        <>
                          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                          <span className="text-emerald-300">Verified: Document Answers Question</span>
                        </>
                      ) : (
                        <>
                          <AlertCircle className="h-4 w-4 text-amber-400" />
                          <span className="text-amber-300">Not Yet Verified</span>
                        </>
                      )}
                    </span>
                    <span className="text-[11px] text-[#858585]">
                      Matched Chunks: {gap.verification_result.matched_chunks ?? 0}
                    </span>
                  </div>
                  {gap.verification_result.reason && (
                    <p className="text-[#E0E0E0]">{gap.verification_result.reason}</p>
                  )}
                  {gap.verification_result.evidence_snippets &&
                    gap.verification_result.evidence_snippets.length > 0 && (
                      <div className="space-y-2 pt-1">
                        <span className="text-[11px] font-semibold text-[#B8B8B8]">
                          Retrieved Evidence Snippets
                        </span>
                        {gap.verification_result.evidence_snippets.map((ev, i) => (
                          <div
                            key={i}
                            className="p-2.5 rounded-sm bg-[#000000]/70 border border-[#303030] text-[11px] text-[#D0D0D0]"
                          >
                            <div className="text-[#FFD700] font-medium mb-1">
                              {ev.document_title || 'Document'}
                              {ev.page_number ? ` · Page ${ev.page_number}` : ''}
                              {ev.section_title ? ` · ${ev.section_title}` : ''}
                            </div>
                            <p className="line-clamp-3">{ev.snippet}</p>
                          </div>
                        ))}
                      </div>
                    )}
                </div>
              ) : (
                <p className="text-xs text-[#777777]">
                  Upload and index an official document, then click &ldquo;Verify Relevance&rdquo; before resolving this gap.
                </p>
              )}
            </div>
          </div>

          {/* Right Column: Workflow Actions, Notes, Activity History */}
          <div className="space-y-6">
            {/* Workflow Actions */}
            <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] space-y-3">
              <h2 className="text-sm font-semibold text-[#F5F5F5]">Workflow Actions</h2>

              {!isClosed ? (
                <div className="space-y-2.5">
                  {gap.status === 'pending' && (
                    <button
                      type="button"
                      disabled={busyAction === 'review'}
                      onClick={handleMarkUnderReview}
                      className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-sm bg-[#191919] border border-sky-500/50 text-xs font-semibold text-sky-300 hover:bg-sky-500/10 disabled:opacity-40"
                    >
                      <Clock className="h-3.5 w-3.5" />
                      Mark Under Review
                    </button>
                  )}

                  <button
                    type="button"
                    disabled={!isVerified || busyAction === 'resolve'}
                    onClick={() => setShowResolveModal(true)}
                    className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-sm bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-500 disabled:opacity-40 disabled:cursor-not-allowed"
                    title={
                      isVerified
                        ? 'Mark this knowledge gap as resolved'
                        : 'Upload an official document and pass relevance verification first'
                    }
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Resolve Knowledge Gap
                  </button>

                  {!isVerified && (
                    <p className="text-[11px] text-[#858585]">
                      Resolution is locked until an official document is indexed and relevance verification passes.
                    </p>
                  )}

                  <button
                    type="button"
                    disabled={busyAction === 'reject'}
                    onClick={() => setShowRejectModal(true)}
                    className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-sm bg-[#191919] border border-rose-500/50 text-xs font-semibold text-rose-300 hover:bg-rose-500/10 disabled:opacity-40"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject Request
                  </button>
                </div>
              ) : (
                <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#B8B8B8]">
                  This request is <strong className="text-[#F5F5F5]">{badge.label}</strong>
                  {gap.resolved_at ? ` (${formatTimestamp(gap.resolved_at)})` : ''}.
                </div>
              )}
            </div>

            {/* Admin Notes */}
            <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] space-y-3">
              <h2 className="text-sm font-semibold text-[#F5F5F5] flex items-center gap-2">
                <MessageSquarePlus className="h-4 w-4 text-[#FFD700]" />
                Admin Notes ({gap.admin_notes?.length || 0})
              </h2>

              <form onSubmit={handleAddNote} className="space-y-2">
                <textarea
                  rows={2}
                  value={noteInput}
                  onChange={(e) => setNoteInput(e.target.value)}
                  placeholder="Add internal review note..."
                  className="w-full px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-[#FFD700]"
                />
                <button
                  type="submit"
                  disabled={!noteInput.trim() || busyAction === 'note'}
                  className="w-full px-3 py-1.5 rounded-sm bg-[#191919] border border-[#303030] text-xs font-semibold text-[#FFD700] hover:border-[#FFD700] disabled:opacity-40"
                >
                  Save Note
                </button>
              </form>

              <div className="space-y-2 max-h-56 overflow-y-auto">
                {gap.admin_notes && gap.admin_notes.length > 0 ? (
                  [...gap.admin_notes].reverse().map((n) => (
                    <div
                      key={n.id}
                      className="p-2.5 rounded-sm bg-[#191919] border border-[#2B2B2B] text-xs space-y-1"
                    >
                      <p className="text-[#E5E5E5]">{n.note}</p>
                      <p className="text-[10px] text-[#858585]">
                        {n.author_email || 'Admin'} · {formatTimestamp(n.created_at)}
                      </p>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-[#707070]">No notes recorded yet.</p>
                )}
              </div>
            </div>

            {/* Activity & Resolution History */}
            <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] space-y-3">
              <h2 className="text-sm font-semibold text-[#F5F5F5] flex items-center gap-2">
                <History className="h-4 w-4 text-[#FFD700]" />
                Activity History
              </h2>
              <div className="space-y-2.5 max-h-72 overflow-y-auto">
                {gap.activity_history && gap.activity_history.length > 0 ? (
                  [...gap.activity_history].reverse().map((h, idx) => (
                    <div
                      key={idx}
                      className="p-2.5 rounded-sm bg-[#161616] border-l-2 border-[#FFD700] text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[#F5F5F5]">
                          {h.action.replace(/_/g, ' ')}
                        </span>
                        <span className="text-[10px] text-[#858585]">
                          {h.to_status}
                        </span>
                      </div>
                      {h.note && <p className="text-[11px] text-[#C8C8C8]">{h.note}</p>}
                      <p className="text-[10px] text-[#777777]">
                        {h.actor_email || 'System'} · {formatTimestamp(h.timestamp)}
                      </p>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-[#707070]">No activity history available.</p>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Resolve Confirmation Modal */}
      {showResolveModal && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-sm bg-[#111111] border border-[#303030] p-5 space-y-4">
            <h3 className="text-base font-bold text-[#F5F5F5]">Confirm Resolution</h3>
            <p className="text-xs text-[#B8B8B8]">
              This will mark the knowledge gap as <strong>Resolved</strong>. Future student questions will be answered using the verified official document.
            </p>
            <div>
              <label className="block text-[11px] text-[#858585] mb-1">
                Resolution Notes (optional)
              </label>
              <textarea
                rows={3}
                value={resolutionNotes}
                onChange={(e) => setResolutionNotes(e.target.value)}
                placeholder="e.g., Added BMSIT Attendance Circular 2025-26 and verified retrieval."
                className="w-full px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-[#FFD700]"
              />
            </div>
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowResolveModal(false)}
                className="px-3 py-1.5 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#E0E0E0]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={busyAction === 'resolve'}
                onClick={handleResolveConfirm}
                className="px-4 py-1.5 rounded-sm bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-500 disabled:opacity-40"
              >
                {busyAction === 'resolve' ? 'Resolving...' : 'Confirm Resolve'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Reject Confirmation Modal */}
      {showRejectModal && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-sm bg-[#111111] border border-[#303030] p-5 space-y-4">
            <h3 className="text-base font-bold text-[#F5F5F5]">Reject Knowledge Gap</h3>
            <p className="text-xs text-[#B8B8B8]">
              Provide a clear reason for rejecting this request (e.g., out of institutional scope, duplicate, or invalid query).
            </p>
            <div>
              <label className="block text-[11px] text-[#858585] mb-1">
                Rejection Reason *
              </label>
              <textarea
                rows={3}
                value={rejectionReason}
                onChange={(e) => setRejectionReason(e.target.value)}
                placeholder="Enter rejection reason..."
                className="w-full px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-rose-400"
              />
            </div>
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowRejectModal(false)}
                className="px-3 py-1.5 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#E0E0E0]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!rejectionReason.trim() || busyAction === 'reject'}
                onClick={handleRejectConfirm}
                className="px-4 py-1.5 rounded-sm bg-rose-600 text-white text-xs font-semibold hover:bg-rose-500 disabled:opacity-40"
              >
                {busyAction === 'reject' ? 'Rejecting...' : 'Confirm Reject'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
