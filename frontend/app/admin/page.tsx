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
  Database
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
    <div className="flex-1 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-6 border-b border-slate-200">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-indigo-600" />
            Institutional Administration & Ingestion Monitor
          </h1>
          <p className="text-xs sm:text-sm text-slate-500 mt-1">
            Real-time analytics, vector chunk health, and system diagnostics derived directly from PostgreSQL.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/chat"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-indigo-600 text-xs font-semibold text-white hover:bg-indigo-700 transition shadow-sm"
          >
            <MessageSquare className="h-3.5 w-3.5" />
            Open Admin Chat
          </Link>
          <button
            onClick={loadDashboard}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition shadow-sm"
          >
            <RefreshCw className="h-3.5 w-3.5 text-slate-500" />
            Refresh Metrics
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="p-12 text-center text-xs text-slate-400">Loading system metrics...</div>
      ) : (
        <>
          {/* Key Metrics Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase text-slate-400">Indexed Documents</span>
                <div className="text-2xl font-black text-slate-900 mt-1">
                  {analytics?.documents?.indexed || 0}
                  <span className="text-xs font-normal text-slate-400 ml-1.5">
                    / {analytics?.documents?.total || 0} total
                  </span>
                </div>
              </div>
              <div className="h-10 w-10 rounded-xl bg-emerald-50 border border-emerald-100 flex items-center justify-center text-emerald-600">
                <FileCheck className="h-5 w-5" />
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase text-slate-400">Vector Embeddings</span>
                <div className="text-2xl font-black text-slate-900 mt-1">
                  {analytics?.documents?.total_chunks || 0}
                  <span className="text-xs font-normal text-slate-400 ml-1.5">chunks</span>
                </div>
              </div>
              <div className="h-10 w-10 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600">
                <Layers className="h-5 w-5" />
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase text-slate-400">Average RAG Latency</span>
                <div className="text-2xl font-black text-slate-900 mt-1">
                  {analytics?.conversations?.avg_latency_ms || 0}
                  <span className="text-xs font-normal text-slate-400 ml-1.5">ms</span>
                </div>
              </div>
              <div className="h-10 w-10 rounded-xl bg-blue-50 border border-blue-100 flex items-center justify-center text-blue-600">
                <Clock className="h-5 w-5" />
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase text-slate-400">User Satisfaction</span>
                <div className="text-2xl font-black text-slate-900 mt-1">
                  {analytics?.feedback?.avg_rating || '5.0'}
                  <span className="text-xs font-normal text-slate-400 ml-1.5">/ 5.0</span>
                </div>
              </div>
              <div className="h-10 w-10 rounded-xl bg-amber-50 border border-amber-100 flex items-center justify-center text-amber-600">
                <Star className="h-5 w-5" />
              </div>
            </div>
          </div>

          {/* System Diagnostics & Infrastructure */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-4">
              <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                <Server className="h-4 w-4 text-indigo-600" />
                Backend & Retrieval Infrastructure
              </h2>

              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-slate-600 font-medium">Service Name</span>
                  <span className="font-semibold text-slate-900">{health?.service || 'CampusMind AI'}</span>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-slate-600 font-medium">API Version</span>
                  <span className="font-semibold text-slate-900">{health?.version || '1.0.0'}</span>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-slate-600 font-medium">Database Health</span>
                  <span className="font-semibold text-emerald-600 flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    {health?.database || 'healthy'}
                  </span>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-slate-600 font-medium">Vector Dimensions</span>
                  <span className="font-mono text-slate-800">768 (pgvector)</span>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-slate-600 font-medium">Active AI Provider</span>
                  <span className="font-semibold text-indigo-600">{health?.ai_provider?.toUpperCase() || 'GEMINI'}</span>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-slate-600 font-medium">LLM Model</span>
                  <span className="font-mono text-slate-800">{health?.llm_model || 'gemini-3.8-flash'}</span>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-slate-600 font-medium">Embedding Model</span>
                  <span className="font-mono text-slate-800">{health?.embedding_model || 'models/gemini-embedding-001'}</span>
                </div>
              </div>
            </div>

            <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-4">
              <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                <Database className="h-4 w-4 text-indigo-600" />
                Document Processing Health
              </h2>

              <div className="space-y-3 text-xs">
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
                  <span className="text-slate-600">Pending Policy Review Items</span>
                  <span className="font-bold text-amber-700 px-2 py-0.5 rounded bg-amber-100">
                    {analytics?.policy_governance?.pending_conflicts || 0}
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
                  <span className="text-slate-600">Failed Ingestion Jobs</span>
                  <span className="font-bold text-slate-700 px-2 py-0.5 rounded bg-slate-200">
                    {analytics?.documents?.failed || 0}
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
                  <span className="text-slate-600">Total User Feedback Records</span>
                  <span className="font-bold text-slate-700">
                    {analytics?.feedback?.total || 0} entries
                  </span>
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
