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
  X
} from 'lucide-react';
import { api } from '@/lib/api';
import { CollegeDocument, PolicyConflict } from '@/types';

export default function PolicyComparisonPage() {
  const [documents, setDocuments] = useState<CollegeDocument[]>([]);
  const [docAId, setDocAId] = useState<string>('');
  const [docBId, setDocBId] = useState<string>('');
  const [isComparing, setIsComparing] = useState(false);
  const [comparisonResult, setComparisonResult] = useState<any | null>(null);
  const [conflicts, setConflicts] = useState<PolicyConflict[]>([]);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [docs, cfList] = await Promise.all([
        api.listDocuments(),
        api.listConflicts(),
      ]);
      setDocuments(docs);
      setConflicts(cfList);
      if (docs.length >= 2) {
        setDocAId(docs[0].id);
        setDocBId(docs[1].id);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleCompare = async () => {
    if (!docAId || !docBId || docAId === docBId) return;
    setIsComparing(true);
    try {
      const res = await api.comparePolicies(docAId, docBId);
      setComparisonResult(res);
      // Reload conflicts list
      const cfList = await api.listConflicts();
      setConflicts(cfList);
    } catch (err) {
      console.error(err);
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

  return (
    <div className="flex-1 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full space-y-8">
      {/* Page Header */}
      <div className="pb-6 border-b border-slate-200">
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
          <Scale className="h-6 w-6 text-indigo-600" />
          Policy Intelligence & Conflict Detection
        </h1>
        <p className="text-xs sm:text-sm text-slate-500 mt-1">
          Detect contradictory statements, differing cohort rules, and verify document supersession status across institutional guidelines.
        </p>
      </div>

      {/* Comparison Engine Controls */}
      <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm">
        <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider mb-4 flex items-center gap-2">
          <GitCompare className="h-4 w-4 text-indigo-600" />
          Compare Documents Side-by-Side
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Document A (Baseline)</label>
            <select
              value={docAId}
              onChange={(e) => setDocAId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-indigo-500 bg-white"
            >
              {documents.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.title} ({d.academic_year} • v{d.version})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Document B (Comparison Target)</label>
            <select
              value={docBId}
              onChange={(e) => setDocBId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-indigo-500 bg-white"
            >
              {documents.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.title} ({d.academic_year} • v{d.version})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="mt-4 flex justify-end">
          <button
            onClick={handleCompare}
            disabled={isComparing || !docAId || !docBId || docAId === docBId}
            className="px-5 py-2.5 rounded-xl bg-indigo-600 text-white font-semibold text-xs hover:bg-indigo-700 disabled:opacity-50 transition shadow-sm flex items-center gap-2"
          >
            {isComparing ? 'Analyzing Clauses...' : 'Run Policy Diff'}
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Diff Result */}
        {comparisonResult && (
          <div className="mt-6 pt-6 border-t border-slate-100">
            <div className="flex items-center gap-2 mb-3">
              {comparisonResult.has_conflicts ? (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Policy Conflict Detected
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  No Direct Conflicts Found
                </span>
              )}
            </div>

            <p className="text-xs text-slate-600 leading-relaxed font-medium">
              {comparisonResult.summary}
            </p>

            {comparisonResult.differences.length > 0 && (
              <div className="mt-4 border border-slate-200 rounded-xl overflow-hidden">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
                    <tr>
                      <th className="p-3">Clause</th>
                      <th className="p-3">{comparisonResult.document_a_title}</th>
                      <th className="p-3">{comparisonResult.document_b_title}</th>
                      <th className="p-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {comparisonResult.differences.map((diff: any, idx: number) => (
                      <tr key={idx} className="hover:bg-slate-50/50">
                        <td className="p-3 font-semibold text-slate-800">{diff.clause}</td>
                        <td className="p-3 text-slate-600 font-mono">{diff.document_a_value}</td>
                        <td className="p-3 text-slate-600 font-mono">{diff.document_b_value}</td>
                        <td className="p-3">
                          <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-amber-100 text-amber-800">
                            {diff.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Flagged Institutional Conflicts Ledger */}
      <div className="space-y-4">
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
          <ShieldAlert className="h-5 w-5 text-amber-600" />
          Flagged Policy Conflicts & Administrative Actions
        </h2>

        {conflicts.length === 0 ? (
          <div className="p-8 text-center bg-white rounded-2xl border border-slate-200 text-xs text-slate-400">
            No unresolved policy conflicts recorded.
          </div>
        ) : (
          <div className="space-y-3">
            {conflicts.map((cf) => (
              <div
                key={cf.id}
                className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm flex flex-col md:flex-row items-start md:items-center justify-between gap-4"
              >
                <div className="space-y-1 max-w-2xl">
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
                      {cf.conflict_type.replace(/_/g, ' ')}
                    </span>
                    <span className="text-xs text-slate-400 font-medium">
                      Confidence: {(cf.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="text-xs font-medium text-slate-800 leading-relaxed">
                    {cf.description}
                  </p>
                  <div className="text-[11px] text-slate-400">
                    Referenced Documents: <span className="font-semibold text-slate-600">{cf.doc_a_title}</span> vs <span className="font-semibold text-slate-600">{cf.doc_b_title}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <span className={`text-[11px] font-semibold px-2.5 py-1 rounded-full ${
                    cf.review_status === 'pending'
                      ? 'bg-amber-50 text-amber-800 border border-amber-200'
                      : 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                  }`}>
                    {cf.review_status.toUpperCase()}
                  </span>

                  {cf.review_status === 'pending' && (
                    <div className="flex items-center gap-1.5 ml-2">
                      <button
                        onClick={() => handleUpdateStatus(cf.id, 'confirmed_superseded')}
                        className="px-2.5 py-1 rounded-lg text-xs font-medium bg-indigo-50 text-indigo-700 hover:bg-indigo-100 transition"
                      >
                        Confirm Superseded
                      </button>
                      <button
                        onClick={() => handleUpdateStatus(cf.id, 'resolved')}
                        className="px-2.5 py-1 rounded-lg text-xs font-medium bg-emerald-50 text-emerald-700 hover:bg-emerald-100 transition"
                      >
                        Resolve
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
