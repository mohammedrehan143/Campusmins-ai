'use client';

import React, { useState, useEffect } from 'react';
import {
  Scale,
  AlertTriangle,
  CheckCircle2,
  GitCompare,
  ArrowRight,
  ShieldAlert,
  Clock,
  Check,
  X,
  PlusCircle,
  MinusCircle,
  RefreshCw,
  FileText,
  Upload,
  Loader2,
  Sparkles
} from 'lucide-react';
import { api } from '@/lib/api';
import { CollegeDocument, PolicyConflict, PolicyCompareResponse, PolicyChangeItem } from '@/types';

export default function PolicyComparisonPage() {
  const [documents, setDocuments] = useState<CollegeDocument[]>([]);
  const [docAId, setDocAId] = useState<string>('');
  const [docBId, setDocBId] = useState<string>('');
  const [topicFocus, setTopicFocus] = useState<string>('');
  const [isComparing, setIsComparing] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [comparisonResult, setComparisonResult] = useState<PolicyCompareResponse | null>(null);
  const [conflicts, setConflicts] = useState<PolicyConflict[]>([]);
  const [loading, setLoading] = useState(true);

  // Quick upload for comparison (faculty/admin)
  const [userRole, setUserRole] = useState<string>('student');
  const [uploadingSlot, setUploadingSlot] = useState<'A' | 'B' | null>(null);

  useEffect(() => {
    if (typeof window !== 'undefined') {
      try {
        const saved = localStorage.getItem('campusmind_user');
        if (saved) setUserRole(JSON.parse(saved)?.role || 'student');
      } catch {}
    }
    loadData();
  }, []);

  const canUpload = ['faculty', 'department_admin', 'super_admin'].includes(userRole);

  const loadData = async () => {
    setLoading(true);
    try {
      const [docs, cfList] = await Promise.all([
        api.listDocuments(),
        api.listConflicts(),
      ]);
      const validDocs = Array.isArray(docs) ? docs : [];
      setDocuments(validDocs);
      setConflicts(Array.isArray(cfList) ? cfList : []);
      if (validDocs.length >= 2) {
        setDocAId((prev) => prev || validDocs[0].id);
        setDocBId((prev) => prev || validDocs[1].id);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const handleQuickUpload = async (slot: 'A' | 'B', file: File | undefined) => {
    if (!file) return;
    setUploadingSlot(slot);
    setCompareError(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('title', file.name.replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' '));
      fd.append('document_category', 'academic_regulations');
      fd.append('academic_year', '2025-2026');
      fd.append('version', '1.0');
      const created = await api.uploadDocument(fd);
      await loadData();
      if (slot === 'A') setDocAId(created.id);
      else setDocBId(created.id);
    } catch (err: any) {
      setCompareError(err?.message || `Failed to upload Document ${slot}`);
    } finally {
      setUploadingSlot(null);
    }
  };

  const handleCompare = async () => {
    if (!docAId || !docBId) return;
    if (docAId === docBId) {
      setCompareError('Please select two different documents to compare.');
      return;
    }
    setIsComparing(true);
    setCompareError(null);
    try {
      const res = await api.comparePolicies(docAId, docBId, topicFocus);
      setComparisonResult(res);
      const cfList = await api.listConflicts();
      setConflicts(Array.isArray(cfList) ? cfList : []);
    } catch (err: any) {
      setCompareError(err?.message || 'Policy comparison failed.');
    } finally {
      setIsComparing(false);
    }
  };

  const handleUpdateStatus = async (conflictId: string, status: string) => {
    try {
      await api.updateConflictStatus(conflictId, status);
      setConflicts((prev) =>
        prev.map((c) => (c.id === conflictId ? { ...c, review_status: status as any } : c))
      );
    } catch (e) {
      console.error(e);
    }
  };

  const addedRules = comparisonResult?.added_rules || [];
  const removedRules = comparisonResult?.removed_rules || [];
  const modifiedRules = comparisonResult?.modified_rules || [];

  return (
    <div className="flex-1 bg-[#050505] text-[#F5F5F5]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full space-y-8">
        {/* Page Header */}
        <div className="pb-6 border-b border-[#303030] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#D6B65A] mb-1">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Policy Comparison</span>
            </div>
            <h1 className="text-2xl font-bold text-[#F5F5F5] tracking-tight flex items-center gap-2">
              <Scale className="h-6 w-6 text-[#D6B65A]" />
              Policy Intelligence &amp; Circular Diff
            </h1>
            <p className="text-xs sm:text-sm text-[#B8B8B8] mt-1">
              Compare two BMSIT&amp;M documents side-by-side to uncover added, removed, and modified rules, changed dates or percentages, practical impacts, and exact source citations.
            </p>
          </div>
        </div>

        {/* Comparison Engine Controls */}
        <div className="p-6 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
          <h2 className="text-xs font-bold text-[#B8B8B8] uppercase tracking-wider flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-[#D6B65A]" />
            Select or Upload Two Documents to Compare
          </h2>

          {loading ? (
            <div className="py-6 flex items-center gap-2 text-xs text-[#B8B8B8]">
              <Loader2 className="h-4 w-4 animate-spin text-[#D6B65A]" />
              <span>Loading institutional documents...</span>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-sm bg-[#191919] border border-[#303030] space-y-2">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-[#F5F5F5]">Document A (Baseline / Older)</label>
                    {canUpload && (
                      <label className="text-[11px] text-[#D6B65A] hover:text-[#E8CA75] cursor-pointer inline-flex items-center gap-1 transition">
                        <Upload className="h-3 w-3" />
                        <span>{uploadingSlot === 'A' ? 'Uploading...' : 'Upload PDF'}</span>
                        <input
                          type="file"
                          accept=".pdf,.docx,.txt"
                          className="hidden"
                          onChange={(e) => handleQuickUpload('A', e.target.files?.[0])}
                        />
                      </label>
                    )}
                  </div>
                  <select
                    value={docAId}
                    onChange={(e) => setDocAId(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-sm border border-[#303030] text-xs text-[#F5F5F5] focus:ring-1 focus:ring-[#D6B65A] focus:border-[#D6B65A] focus:outline-none bg-[#050505]"
                  >
                    {documents.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.title} ({d.academic_year} • v{d.version} • {d.processing_status})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="p-4 rounded-sm bg-[#191919] border border-[#303030] space-y-2">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-[#F5F5F5]">Document B (Comparison / Newer)</label>
                    {canUpload && (
                      <label className="text-[11px] text-[#D6B65A] hover:text-[#E8CA75] cursor-pointer inline-flex items-center gap-1 transition">
                        <Upload className="h-3 w-3" />
                        <span>{uploadingSlot === 'B' ? 'Uploading...' : 'Upload PDF'}</span>
                        <input
                          type="file"
                          accept=".pdf,.docx,.txt"
                          className="hidden"
                          onChange={(e) => handleQuickUpload('B', e.target.files?.[0])}
                        />
                      </label>
                    )}
                  </div>
                  <select
                    value={docBId}
                    onChange={(e) => setDocBId(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-sm border border-[#303030] text-xs text-[#F5F5F5] focus:ring-1 focus:ring-[#D6B65A] focus:border-[#D6B65A] focus:outline-none bg-[#050505]"
                  >
                    {documents.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.title} ({d.academic_year} • v{d.version} • {d.processing_status})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between pt-1">
                <input
                  type="text"
                  value={topicFocus}
                  onChange={(e) => setTopicFocus(e.target.value)}
                  placeholder="Optional focus (e.g., attendance %, backlog eligibility, exam fees, deadlines)..."
                  className="flex-1 px-3.5 py-2 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#F5F5F5] placeholder-[#858585] focus:outline-none focus:ring-1 focus:ring-[#D6B65A] focus:border-[#D6B65A]"
                />
                <button
                  onClick={handleCompare}
                  disabled={isComparing || !docAId || !docBId || docAId === docBId}
                  className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-sm bg-[#D6B65A] text-[#050505] font-semibold text-xs hover:bg-[#E8CA75] disabled:opacity-50 transition shrink-0"
                >
                  {isComparing ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Comparing Policies...
                    </>
                  ) : (
                    <>
                      Run Policy Intelligence
                      <ArrowRight className="h-3.5 w-3.5" />
                    </>
                  )}
                </button>
              </div>
            </>
          )}

          {compareError && (
            <div className="p-3 rounded-sm bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{compareError}</span>
            </div>
          )}

          {/* Side-by-Side Comparison Results */}
          {comparisonResult && (
            <div className="mt-6 pt-6 border-t border-[#303030] space-y-6">
              {/* Summary & Newer Document Banner */}
              <div className="p-4 rounded-sm bg-[#191919] border border-[#303030] space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {comparisonResult.has_conflicts ? (
                      <AlertTriangle className="h-4 w-4 text-[#D6B65A]" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    )}
                    <span className="text-sm font-bold text-[#F5F5F5]">
                      {comparisonResult.document_a_title} vs. {comparisonResult.document_b_title}
                    </span>
                  </div>
                  <span
                    className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${
                      comparisonResult.newer_document === 'undetermined'
                        ? 'bg-[#111111] text-[#B8B8B8] border-[#303030]'
                        : 'bg-[#D6B65A]/15 text-[#D6B65A] border-[#D6B65A]/40'
                    }`}
                  >
                    {comparisonResult.newer_document === 'document_a'
                      ? `Newer: ${comparisonResult.document_a_title}`
                      : comparisonResult.newer_document === 'document_b'
                      ? `Newer: ${comparisonResult.document_b_title}`
                      : comparisonResult.newer_document === 'equal'
                      ? 'Same Effective Date'
                      : 'Newer Policy: Undetermined'}
                  </span>
                </div>
                <p className="text-xs text-[#B8B8B8] leading-relaxed">{comparisonResult.summary}</p>
                {comparisonResult.newer_document_reason && (
                  <p className="text-[11px] text-[#858585]">
                    Timeline basis: {comparisonResult.newer_document_reason}
                  </p>
                )}
              </div>

              {/* Change Counts */}
              <div className="grid grid-cols-3 gap-3">
                <div className="p-3.5 rounded-sm bg-emerald-500/10 border border-emerald-500/25">
                  <div className="text-[11px] text-emerald-300 font-semibold flex items-center gap-1.5">
                    <PlusCircle className="h-3.5 w-3.5" /> Added Rules
                  </div>
                  <div className="text-xl font-bold text-[#F5F5F5] mt-1">{addedRules.length}</div>
                </div>
                <div className="p-3.5 rounded-sm bg-[#D6B65A]/10 border border-[#D6B65A]/30">
                  <div className="text-[11px] text-[#D6B65A] font-semibold flex items-center gap-1.5">
                    <RefreshCw className="h-3.5 w-3.5" /> Modified Rules
                  </div>
                  <div className="text-xl font-bold text-[#F5F5F5] mt-1">{modifiedRules.length}</div>
                </div>
                <div className="p-3.5 rounded-sm bg-rose-500/10 border border-rose-500/25">
                  <div className="text-[11px] text-rose-300 font-semibold flex items-center gap-1.5">
                    <MinusCircle className="h-3.5 w-3.5" /> Removed Rules
                  </div>
                  <div className="text-xl font-bold text-[#F5F5F5] mt-1">{removedRules.length}</div>
                </div>
              </div>

              {/* Structured Side-by-Side Diff Cards */}
              {addedRules.length + removedRules.length + modifiedRules.length === 0 ? (
                <div className="p-5 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#858585]">
                  No concrete rule additions, removals, or modifications were detected across the indexed text of these two documents.
                </div>
              ) : (
                <div className="space-y-3">
                  {[...modifiedRules, ...addedRules, ...removedRules].map((item: PolicyChangeItem, idx: number) => (
                    <div key={idx} className="p-4 rounded-sm bg-[#191919] border border-[#303030] space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-[#F5F5F5]">{item.topic}</span>
                        <span
                          className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full border ${
                            item.change_type === 'added'
                              ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                              : item.change_type === 'removed'
                              ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                              : 'bg-[#D6B65A]/15 text-[#D6B65A] border-[#D6B65A]/40'
                          }`}
                        >
                          {item.change_type}
                        </span>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                        <div className="p-3 rounded-sm bg-[#111111] border border-[#303030]">
                          <div className="text-[10px] font-semibold text-[#858585] uppercase mb-1">
                            {comparisonResult.document_a_title}
                          </div>
                          <div className="text-[#F5F5F5] font-medium">
                            {item.document_a_value || <span className="text-[#858585] italic">Not present</span>}
                          </div>
                          {item.doc_a_citation && (
                            <div className="mt-2 pt-2 border-t border-[#303030] text-[11px] text-[#B8B8B8]">
                              <span className="text-[#D6B65A] font-semibold">Page {item.doc_a_citation.page_number}</span>
                              {item.doc_a_citation.filename && ` • ${item.doc_a_citation.filename}`}
                              <p className="mt-1 line-clamp-2 text-[#858585]">&ldquo;{item.doc_a_citation.snippet}&rdquo;</p>
                            </div>
                          )}
                        </div>

                        <div className="p-3 rounded-sm bg-[#111111] border border-[#303030]">
                          <div className="text-[10px] font-semibold text-[#858585] uppercase mb-1">
                            {comparisonResult.document_b_title}
                          </div>
                          <div className="text-[#F5F5F5] font-medium">
                            {item.document_b_value || <span className="text-[#858585] italic">Not present</span>}
                          </div>
                          {item.doc_b_citation && (
                            <div className="mt-2 pt-2 border-t border-[#303030] text-[11px] text-[#B8B8B8]">
                              <span className="text-[#D6B65A] font-semibold">Page {item.doc_b_citation.page_number}</span>
                              {item.doc_b_citation.filename && ` • ${item.doc_b_citation.filename}`}
                              <p className="mt-1 line-clamp-2 text-[#858585]">&ldquo;{item.doc_b_citation.snippet}&rdquo;</p>
                            </div>
                          )}
                        </div>
                      </div>

                      <div className="text-xs text-[#B8B8B8] bg-[#111111] rounded-sm px-3 py-2 border border-[#303030]">
                        <span className="font-semibold text-[#D6B65A]">Practical Impact: </span>
                        {item.practical_impact}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Detected Conflicts Resolution Log */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-[#F5F5F5] flex items-center gap-2">
              <ShieldAlert className="h-5 w-5 text-[#D6B65A]" />
              Institutional Conflict &amp; Supersession Log
            </h2>
            <span className="text-xs text-[#858585] font-medium">{conflicts.length} Recorded</span>
          </div>

          {conflicts.length === 0 ? (
            <div className="p-8 rounded-sm bg-[#111111] border border-[#303030] text-center text-[#858585] text-sm">
              No policy conflicts detected across active documents.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4">
              {conflicts.map((cf) => (
                <div
                  key={cf.id}
                  className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                >
                  <div className="space-y-1.5 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                          cf.review_status === 'pending'
                            ? 'bg-[#D6B65A]/15 text-[#D6B65A] border-[#D6B65A]/40'
                            : cf.review_status === 'confirmed_superseded'
                            ? 'bg-[#D6B65A]/20 text-[#E8CA75] border-[#D6B65A]/50'
                            : cf.review_status === 'resolved'
                            ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                            : 'bg-[#191919] text-[#858585] border-[#303030]'
                        }`}
                      >
                        {cf.review_status.replace('_', ' ').toUpperCase()}
                      </span>
                      <span className="text-xs font-semibold text-[#B8B8B8]">
                        Confidence: {(cf.confidence * 100).toFixed(0)}%
                      </span>
                      <span className="text-[11px] text-[#858585] flex items-center gap-1">
                        <Clock className="h-3 w-3" /> {new Date(cf.created_at).toLocaleDateString()}
                      </span>
                    </div>

                    <p className="text-xs sm:text-sm text-[#F5F5F5] font-medium leading-relaxed">
                      {cf.description}
                    </p>

                    <div className="flex items-center gap-2 text-[11px] text-[#858585]">
                      <span className="font-semibold text-[#B8B8B8]">{cf.doc_a_title}</span>
                      <span>vs.</span>
                      <span className="font-semibold text-[#B8B8B8]">{cf.doc_b_title}</span>
                    </div>
                  </div>

                  {canUpload && cf.review_status === 'pending' && (
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        onClick={() => handleUpdateStatus(cf.id, 'confirmed_superseded')}
                        className="px-3 py-1.5 rounded-sm bg-[#D6B65A] text-[#050505] hover:bg-[#E8CA75] text-xs font-semibold transition flex items-center gap-1"
                      >
                        <Check className="h-3.5 w-3.5" /> Confirm Supersession
                      </button>
                      <button
                        onClick={() => handleUpdateStatus(cf.id, 'dismissed')}
                        className="px-3 py-1.5 rounded-sm bg-[#191919] border border-[#303030] text-[#B8B8B8] hover:border-[#E8CA75]/60 hover:text-[#F5F5F5] text-xs font-semibold transition flex items-center gap-1"
                      >
                        <X className="h-3.5 w-3.5" /> Dismiss
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
