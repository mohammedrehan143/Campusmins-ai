'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  FileText,
  Filter,
  HelpCircle,
  RefreshCw,
  Search,
  ShieldCheck,
  TrendingUp,
  Upload,
  XCircle,
} from 'lucide-react';
import { api } from '@/lib/api';
import {
  KnowledgeGapItem,
  KnowledgeGapStats,
  KnowledgeGapStatus,
} from '@/types';

const STATUS_META: Record<
  KnowledgeGapStatus,
  { label: string; badgeClass: string }
> = {
  pending: {
    label: 'Pending',
    badgeClass: 'bg-[#FFD700]/15 text-[#FFD700] border-[#FFD700]/40',
  },
  under_review: {
    label: 'Under Review',
    badgeClass: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
  },
  document_uploaded: {
    label: 'Document Uploaded',
    badgeClass: 'bg-purple-500/15 text-purple-300 border-purple-500/40',
  },
  resolved: {
    label: 'Resolved',
    badgeClass: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  },
  rejected: {
    label: 'Rejected',
    badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
  },
};

export default function AdminKnowledgeGapsPage() {
  const [stats, setStats] = useState<KnowledgeGapStats | null>(null);
  const [items, setItems] = useState<KnowledgeGapItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const pageSize = 15;

  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [topicFilter, setTopicFilter] = useState<string>('all');
  const [searchInput, setSearchInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [statsRes, listRes] = await Promise.all([
        api.getKnowledgeGapStats(),
        api.listKnowledgeGaps({
          status: statusFilter,
          topic: topicFilter,
          search: searchQuery,
          page,
          page_size: pageSize,
        }),
      ]);
      setStats(statsRes);
      setItems(listRes.items || []);
      setTotal(listRes.total || 0);
      setTotalPages(listRes.total_pages || 1);
    } catch (err: any) {
      setError(err?.message || 'Failed to load knowledge gap queue.');
    } finally {
      setIsLoading(false);
    }
  }, [statusFilter, topicFilter, searchQuery, page]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setSearchQuery(searchInput.trim());
  };

  const handleSelectStatus = (nextStatus: string) => {
    setPage(1);
    setStatusFilter(nextStatus);
  };

  const handleSelectTopic = (nextTopic: string) => {
    setPage(1);
    setTopicFilter((prev) => (prev === nextTopic ? 'all' : nextTopic));
  };

  const formatDate = (iso?: string | null) => {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '—';
    return d.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  return (
    <div className="flex-1 bg-[#000000] text-[#F5F5F5]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full space-y-6">
        {/* Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-6 border-b border-[#303030]">
          <div>
            <div className="flex items-center gap-2 text-xs text-[#858585] mb-1">
              <Link
                href="/admin"
                className="inline-flex items-center gap-1 hover:text-[#FFD700] transition"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Admin Dashboard
              </Link>
              <span>/</span>
              <span className="text-[#FFD700]">Knowledge Gap Queue</span>
            </div>
            <h1 className="text-2xl font-bold text-[#F5F5F5] tracking-tight flex items-center gap-2">
              <HelpCircle className="h-6 w-6 text-[#FFD700]" />
              Admin Knowledge Gap Queue
            </h1>
            <p className="text-xs sm:text-sm text-[#B8B8B8] mt-1">
              Unanswered student questions prioritized by demand. Upload official documents, verify retrieval evidence, and close institutional gaps.
            </p>
          </div>

          <button
            onClick={loadQueue}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-sm bg-[#191919] border border-[#303030] text-xs font-semibold text-[#F5F5F5] hover:border-[#FFE44D]/60 hover:text-[#FFE44D] transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-[#FFD700] ${isLoading ? 'animate-spin' : ''}`} />
            Refresh Queue
          </button>
        </div>

        {/* Stats Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            { key: 'all', label: 'Total Gaps', value: stats?.total ?? 0, icon: HelpCircle, accent: 'text-[#F5F5F5]' },
            { key: 'pending', label: 'Pending', value: stats?.pending ?? 0, icon: Clock, accent: 'text-[#FFD700]' },
            { key: 'under_review', label: 'Under Review', value: stats?.under_review ?? 0, icon: ShieldCheck, accent: 'text-sky-400' },
            { key: 'document_uploaded', label: 'Doc Uploaded', value: stats?.document_uploaded ?? 0, icon: Upload, accent: 'text-purple-400' },
            { key: 'resolved', label: 'Resolved', value: stats?.resolved ?? 0, icon: CheckCircle2, accent: 'text-emerald-400' },
            { key: 'rejected', label: 'Rejected', value: stats?.rejected ?? 0, icon: XCircle, accent: 'text-rose-400' },
          ].map((card) => {
            const Icon = card.icon;
            const active = statusFilter === card.key;
            return (
              <button
                key={card.key}
                type="button"
                onClick={() => handleSelectStatus(card.key)}
                className={`p-4 rounded-sm border text-left transition ${
                  active
                    ? 'bg-[#191919] border-[#FFD700]'
                    : 'bg-[#111111] border-[#303030] hover:border-[#555555]'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-medium text-[#858585] uppercase tracking-wider">
                    {card.label}
                  </span>
                  <Icon className={`h-4 w-4 ${card.accent}`} />
                </div>
                <p className={`text-2xl font-bold mt-2 ${card.accent}`}>{card.value}</p>
              </button>
            );
          })}
        </div>

        {/* Most Requested Topics */}
        {stats && stats.top_topics && stats.top_topics.length > 0 && (
          <div className="p-4 rounded-sm bg-[#111111] border border-[#303030] space-y-2.5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#F5F5F5] uppercase tracking-wider">
                <TrendingUp className="h-4 w-4 text-[#FFD700]" />
                Most Requested Topics
              </div>
              {topicFilter !== 'all' && (
                <button
                  type="button"
                  onClick={() => handleSelectTopic('all')}
                  className="text-xs text-[#FFD700] hover:underline"
                >
                  Clear Topic Filter
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {stats.top_topics.map((t) => {
                const selected = topicFilter === t.topic;
                return (
                  <button
                    key={t.topic}
                    type="button"
                    onClick={() => handleSelectTopic(t.topic)}
                    className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-sm text-xs border transition ${
                      selected
                        ? 'bg-[#FFD700] text-[#000000] border-[#FFD700] font-semibold'
                        : 'bg-[#191919] text-[#E0E0E0] border-[#303030] hover:border-[#FFD700]/60'
                    }`}
                  >
                    <span>{t.topic}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded-sm text-[10px] font-bold ${
                        selected ? 'bg-[#000000]/20 text-[#000000]' : 'bg-[#000000] text-[#FFD700]'
                      }`}
                    >
                      {t.total_occurrences} asks · {t.count} items
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Filter & Search Bar */}
        <div className="p-4 rounded-sm bg-[#111111] border border-[#303030] flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3">
          <form onSubmit={handleSearchSubmit} className="flex-1 flex items-center gap-2">
            <div className="relative flex-1">
              <Search className="h-4 w-4 text-[#858585] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search student questions, topics, or missing details..."
                className="w-full pl-9 pr-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs sm:text-sm text-[#F5F5F5] placeholder-[#707070] focus:outline-none focus:border-[#FFD700]"
              />
            </div>
            <button
              type="submit"
              className="px-3.5 py-2 rounded-sm bg-[#FFD700] text-[#000000] text-xs font-semibold hover:bg-[#FFE44D] transition"
            >
              Search
            </button>
            {searchQuery && (
              <button
                type="button"
                onClick={() => {
                  setSearchInput('');
                  setSearchQuery('');
                  setPage(1);
                }}
                className="px-3 py-2 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#B8B8B8] hover:text-[#F5F5F5]"
              >
                Reset
              </button>
            )}
          </form>

          <div className="flex items-center gap-2">
            <Filter className="h-4 w-4 text-[#858585]" />
            <select
              value={statusFilter}
              onChange={(e) => handleSelectStatus(e.target.value)}
              className="px-3 py-2 rounded-sm bg-[#000000] border border-[#303030] text-xs text-[#F5F5F5] focus:outline-none focus:border-[#FFD700]"
            >
              <option value="all">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="under_review">Under Review</option>
              <option value="document_uploaded">Document Uploaded</option>
              <option value="resolved">Resolved</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>
        </div>

        {/* Error Banner */}
        {error && (
          <div className="p-4 rounded-sm bg-rose-950/40 border border-rose-500/40 text-rose-200 text-xs flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Queue Table */}
        <div className="rounded-sm bg-[#111111] border border-[#303030] overflow-hidden">
          {isLoading ? (
            <div className="p-12 text-center text-xs text-[#858585]">
              Loading knowledge gap requests...
            </div>
          ) : items.length === 0 ? (
            <div className="p-12 text-center space-y-2">
              <HelpCircle className="h-8 w-8 text-[#555555] mx-auto" />
              <p className="text-sm font-medium text-[#E0E0E0]">No knowledge gaps match your filters</p>
              <p className="text-xs text-[#858585]">
                When students ask questions that lack verified institutional evidence, they appear here automatically.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-[#303030] bg-[#191919] text-[11px] font-semibold text-[#858585] uppercase tracking-wider">
                    <th className="py-3 px-4">Student Question</th>
                    <th className="py-3 px-4">Topic</th>
                    <th className="py-3 px-4 text-center">Requests</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Linked Document</th>
                    <th className="py-3 px-4">Updated</th>
                    <th className="py-3 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#252525] text-xs">
                  {items.map((item) => {
                    const meta = STATUS_META[item.status] || STATUS_META.pending;
                    return (
                      <tr key={item.id} className="hover:bg-[#161616] transition">
                        <td className="py-3.5 px-4 max-w-md">
                          <Link
                            href={`/admin/knowledge-gaps/${item.id}`}
                            className="font-medium text-[#F5F5F5] hover:text-[#FFD700] transition line-clamp-2"
                          >
                            {item.query}
                          </Link>
                          <div className="flex flex-wrap items-center gap-2 mt-1 text-[11px] text-[#858585]">
                            {item.question_variations?.length > 0 && (
                              <span className="text-[#B8B8B8]">
                                +{item.question_variations.length} variation{item.question_variations.length > 1 ? 's' : ''}
                              </span>
                            )}
                            {item.department_name && (
                              <span>Dept: {item.department_name}</span>
                            )}
                          </div>
                        </td>
                        <td className="py-3.5 px-4 whitespace-nowrap">
                          <span className="px-2 py-1 rounded-sm bg-[#191919] border border-[#303030] text-[11px] text-[#E0E0E0]">
                            {item.detected_topic || 'General'}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-center whitespace-nowrap">
                          <span className="inline-flex items-center justify-center min-w-[2rem] px-2 py-0.5 rounded-sm bg-[#FFD700]/10 border border-[#FFD700]/30 text-[#FFD700] font-bold">
                            {item.occurrence_count}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 whitespace-nowrap">
                          <span className={`inline-flex items-center px-2.5 py-0.5 rounded-sm border text-[11px] font-medium ${meta.badgeClass}`}>
                            {meta.label}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 whitespace-nowrap">
                          {item.document ? (
                            <div className="flex items-center gap-1.5 text-[11px]">
                              <FileText className="h-3.5 w-3.5 text-[#FFD700] shrink-0" />
                              <span className="text-[#E0E0E0] max-w-[160px] truncate" title={item.document.title}>
                                {item.document.title}
                              </span>
                              {item.verification_result?.verified && (
                                <span title="Relevance verified" className="inline-flex shrink-0">
                                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                                </span>
                              )}
                            </div>
                          ) : (
                            <span className="text-[#666666] text-[11px]">None attached</span>
                          )}
                        </td>
                        <td className="py-3.5 px-4 whitespace-nowrap text-[#858585]">
                          {formatDate(item.updated_at)}
                        </td>
                        <td className="py-3.5 px-4 text-right whitespace-nowrap">
                          <Link
                            href={`/admin/knowledge-gaps/${item.id}`}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-sm bg-[#191919] border border-[#303030] text-xs font-medium text-[#FFD700] hover:border-[#FFD700] transition"
                          >
                            Review
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination Footer */}
          {total > 0 && (
            <div className="px-4 py-3 border-t border-[#303030] bg-[#141414] flex items-center justify-between text-xs text-[#858585]">
              <span>
                Showing page <strong className="text-[#F5F5F5]">{page}</strong> of{' '}
                <strong className="text-[#F5F5F5]">{totalPages}</strong> ({total} total request{total === 1 ? '' : 's'})
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-sm bg-[#191919] border border-[#303030] text-[#E0E0E0] disabled:opacity-40 hover:border-[#FFD700]/60"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Prev
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-sm bg-[#191919] border border-[#303030] text-[#E0E0E0] disabled:opacity-40 hover:border-[#FFD700]/60"
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
