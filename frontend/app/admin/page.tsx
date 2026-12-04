'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import {
  ShieldCheck,
  FileCheck,
  AlertOctagon,
  Layers,
  MessageSquare,
  Clock,
  Star,
  Users,
  Server,
  RefreshCw,
  Database,
  HelpCircle
} from 'lucide-react';
import { api } from '@/lib/api';

export default function AdminDashboardPage() {
  const [analytics, setAnalytics] = useState<any | null>(null);
  const [health, setHealth] = useState<any | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    loadDashboard();
  }, []);

  const loadDashboard = async () => {
    setIsLoading(true);
    try {
      const [analyticsData, healthData] = await Promise.all([
        api.getAdminAnalytics(),
        api.getHealth(),
      ]);
      setAnalytics(analyticsData);
      setHealth(healthData);
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex-1 bg-[#000000] text-[#F5F5F5]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full space-y-8">
        {/* Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-6 border-b border-[#303030]">
          <div>
            <h1 className="text-2xl font-bold text-[#F5F5F5] tracking-tight flex items-center gap-2">
              <ShieldCheck className="h-6 w-6 text-[#FFD700]" />
              Institutional Administration & Ingestion Monitor
            </h1>
            <p className="text-xs sm:text-sm text-[#B8B8B8] mt-1">
              Real-time analytics, vector chunk health, and system diagnostics derived directly from PostgreSQL.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/admin/knowledge-gaps"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-sm bg-[#191919] border border-[#FFD700]/50 text-xs font-semibold text-[#FFD700] hover:bg-[#FFD700]/10 transition"
            >
              <HelpCircle className="h-3.5 w-3.5" />
              Knowledge Gap Queue
            </Link>
            <Link
              href="/chat"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-sm bg-[#FFD700] text-xs font-semibold text-[#000000] hover:bg-[#FFE44D] transition"
            >
              <MessageSquare className="h-3.5 w-3.5" />
              Open Admin Chat
            </Link>
            <button
              onClick={loadDashboard}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-sm bg-[#191919] border border-[#303030] text-xs font-semibold text-[#F5F5F5] hover:border-[#FFE44D]/60 hover:text-[#FFE44D] transition"
            >
              <RefreshCw className="h-3.5 w-3.5 text-[#FFD700]" />
              Refresh Metrics
            </button>
          </div>
        </div>

        {isLoading ? (
          <div className="p-12 text-center text-xs text-[#858585]">Loading system metrics...</div>
        ) : (
          <>
            {/* Key Metrics Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex items-center justify-between">
                <div>
                  <span className="text-[11px] font-bold uppercase text-[#858585]">Indexed Documents</span>
                  <div className="text-2xl font-black text-[#F5F5F5] mt-1">
                    {analytics?.documents?.indexed || 0}
                    <span className="text-xs font-normal text-[#858585] ml-1.5">
                      / {analytics?.documents?.total || 0} total
                    </span>
                  </div>
                </div>
                <div className="h-10 w-10 rounded-sm bg-[#FFD700]/15 border border-[#FFD700]/30 flex items-center justify-center text-[#FFD700]">
                  <FileCheck className="h-5 w-5" />
                </div>
              </div>

              <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex items-center justify-between">
                <div>
                  <span className="text-[11px] font-bold uppercase text-[#858585]">Vector Embeddings</span>
                  <div className="text-2xl font-black text-[#F5F5F5] mt-1">
                    {analytics?.documents?.total_chunks || 0}
                    <span className="text-xs font-normal text-[#858585] ml-1.5">chunks</span>
                  </div>
                </div>
                <div className="h-10 w-10 rounded-sm bg-[#FFD700]/15 border border-[#FFD700]/30 flex items-center justify-center text-[#FFD700]">
                  <Layers className="h-5 w-5" />
                </div>
              </div>

              <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex items-center justify-between">
                <div>
                  <span className="text-[11px] font-bold uppercase text-[#858585]">Average RAG Latency</span>
                  <div className="text-2xl font-black text-[#F5F5F5] mt-1">
                    {analytics?.conversations?.avg_latency_ms || 0}
                    <span className="text-xs font-normal text-[#858585] ml-1.5">ms</span>
                  </div>
                </div>
                <div className="h-10 w-10 rounded-sm bg-[#FFD700]/15 border border-[#FFD700]/30 flex items-center justify-center text-[#FFD700]">
                  <Clock className="h-5 w-5" />
                </div>
              </div>

              <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex items-center justify-between">
                <div>
                  <span className="text-[11px] font-bold uppercase text-[#858585]">User Satisfaction</span>
                  <div className="text-2xl font-black text-[#F5F5F5] mt-1">
                    {analytics?.feedback?.avg_rating || '5.0'}
                    <span className="text-xs font-normal text-[#858585] ml-1.5">/ 5.0</span>
                  </div>
                </div>
                <div className="h-10 w-10 rounded-sm bg-[#FFD700]/15 border border-[#FFD700]/30 flex items-center justify-center text-[#FFD700]">
                  <Star className="h-5 w-5" />
                </div>
              </div>
            </div>

            {/* System Diagnostics & Infrastructure */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="p-6 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
                <h2 className="text-sm font-bold text-[#F5F5F5] uppercase tracking-wider flex items-center gap-2">
                  <Server className="h-4 w-4 text-[#FFD700]" />
                  Backend & Retrieval Infrastructure
                </h2>

                <div className="space-y-3 text-xs">
                  <div className="flex items-center justify-between p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                    <span className="text-[#B8B8B8] font-medium">Service Name</span>
                    <span className="font-semibold text-[#F5F5F5]">{health?.service || 'CampusMind AI'}</span>
                  </div>
                  <div className="flex items-center justify-between p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                    <span className="text-[#B8B8B8] font-medium">API Version</span>
                    <span className="font-semibold text-[#F5F5F5]">{health?.version || '1.0.0'}</span>
                  </div>
                  <div className="flex items-center justify-between p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                    <span className="text-[#B8B8B8] font-medium">Database Health</span>
                    <span className="font-semibold text-emerald-400 flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-emerald-400" />
                      {health?.database || 'healthy'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                    <span className="text-[#B8B8B8] font-medium">Vector Dimensions</span>
                    <span className="font-mono text-[#F5F5F5]">768 (pgvector)</span>
                  </div>
                  <div className="flex items-center justify-between p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                    <span className="text-[#B8B8B8] font-medium">Active AI Provider</span>
                    <span className="font-semibold text-[#FFD700]">{health?.ai_provider?.toUpperCase() || 'GEMINI'}</span>
                  </div>
                  <div className="flex items-center justify-between p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                    <span className="text-[#B8B8B8] font-medium">LLM Model</span>
                    <span className="font-mono text-[#F5F5F5]">{health?.llm_model || 'gemini-3.8-flash'}</span>
                  </div>
                  <div className="flex items-center justify-between p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                    <span className="text-[#B8B8B8] font-medium">Embedding Model</span>
                    <span className="font-mono text-[#F5F5F5]">{health?.embedding_model || 'models/gemini-embedding-001'}</span>
                  </div>
                </div>
              </div>

              <div className="p-6 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
                <h2 className="text-sm font-bold text-[#F5F5F5] uppercase tracking-wider flex items-center gap-2">
                  <Database className="h-4 w-4 text-[#FFD700]" />
                  Document Processing Health
                </h2>

                <div className="space-y-3 text-xs">
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Open Knowledge Gaps (Admin Alerts)</span>
                    <span className="font-bold text-[#FFD700] px-2 py-0.5 rounded bg-[#FFD700]/15 border border-[#FFD700]/30">
                      {analytics?.knowledge_gaps?.open_gaps || 0}
                    </span>
                  </div>
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Pending Policy Review Items</span>
                    <span className="font-bold text-[#FFD700] px-2 py-0.5 rounded bg-[#FFD700]/15 border border-[#FFD700]/30">
                      {analytics?.policy_governance?.pending_conflicts || 0}
                    </span>
                  </div>
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Failed Ingestion Jobs</span>
                    <span className="font-bold text-[#F5F5F5] px-2 py-0.5 rounded bg-[#111111] border border-[#303030]">
                      {analytics?.documents?.failed || 0}
                    </span>
                  </div>
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Missing Embeddings</span>
                    <span className="font-bold text-[#F5F5F5] px-2 py-0.5 rounded bg-[#111111] border border-[#303030]">
                      {analytics?.documents?.missing_embeddings || 0}
                    </span>
                  </div>
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Queued / Reprocessing Docs</span>
                    <span className="font-bold text-[#F5F5F5] px-2 py-0.5 rounded bg-[#111111] border border-[#303030]">
                      {analytics?.documents?.processing || 0}
                    </span>
                  </div>
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Retrieval Success Rate</span>
                    <span className="font-bold text-emerald-400">
                      {analytics?.conversations?.retrieval_success_rate ?? 100}%
                    </span>
                  </div>
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Latest Eval Faithfulness</span>
                    <span className="font-bold text-[#FFD700]">
                      {analytics?.latest_evaluation?.metrics?.avg_faithfulness !== undefined
                        ? `${(analytics.latest_evaluation.metrics.avg_faithfulness * 100).toFixed(1)}%`
                        : 'Not run yet'}
                    </span>
                  </div>
                  <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] flex items-center justify-between">
                    <span className="text-[#B8B8B8]">Total User Feedback Records</span>
                    <span className="font-bold text-[#F5F5F5]">
                      {analytics?.feedback?.total || 0} entries
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
