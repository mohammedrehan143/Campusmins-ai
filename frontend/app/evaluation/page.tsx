'use client';

import React, { useState, useEffect } from 'react';
import {
  BarChart3,
  Play,
  CheckCircle2,
  TrendingUp,
  Clock,
  AlertCircle,
  Database,
  Loader2,
  Layers
} from 'lucide-react';
import { api } from '@/lib/api';
import { EvaluationRun } from '@/types';

const PIPELINE_LABELS: Record<string, string> = {
  vector_only: 'Basic Vector Retrieval',
  hybrid_basic: 'Existing Hybrid (RRF)',
  hybrid_agentic: 'Improved Hybrid (RRF + Reranker + Agentic)',
};

export default function EvaluationPage() {
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [comparedRuns, setComparedRuns] = useState<EvaluationRun[]>([]);
  const [isRunning, setIsRunning] = useState(false);
  const [isComparing, setIsComparing] = useState(false);
  const [sampleSize, setSampleSize] = useState<number>(5);
  const [selectedPipeline, setSelectedPipeline] = useState<string>('hybrid_agentic');
  const [selectedRun, setSelectedRun] = useState<EvaluationRun | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    loadRuns();
  }, []);

  const loadRuns = async () => {
    try {
      const data = await api.getEvaluationRuns();
      const list = Array.isArray(data) ? data : [];
      setRuns(list);
      if (list.length > 0) setSelectedRun(list[0]);
    } catch (e) {
      console.error(e);
    }
  };

  const handleRunEvaluation = async () => {
    setIsRunning(true);
    setErrorMsg(null);
    try {
      const newRun = await api.triggerEvaluationRun('college_benchmark_100.json', sampleSize, selectedPipeline);
      setRuns((prev) => [newRun, ...prev]);
      setSelectedRun(newRun);
    } catch (e: any) {
      setErrorMsg(e?.message || 'Evaluation failed.');
    } finally {
      setIsRunning(false);
    }
  };

  const handleCompareAll = async () => {
    setIsComparing(true);
    setErrorMsg(null);
    try {
      const results = await api.compareEvaluationPipelines('college_benchmark_100.json', sampleSize);
      const list = Array.isArray(results) ? results : [];
      setComparedRuns(list);
      setRuns((prev) => [...list.slice().reverse(), ...prev]);
      if (list.length > 0) setSelectedRun(list[list.length - 1]);
    } catch (e: any) {
      setErrorMsg(e?.message || 'Pipeline comparison failed.');
    } finally {
      setIsComparing(false);
    }
  };

  const latestByPipeline: Record<string, EvaluationRun | undefined> = {
    vector_only: comparedRuns.find((r) => r.pipeline_type === 'vector_only') || runs.find((r) => r.pipeline_type === 'vector_only'),
    hybrid_basic: comparedRuns.find((r) => r.pipeline_type === 'hybrid_basic') || runs.find((r) => r.pipeline_type === 'hybrid_basic'),
    hybrid_agentic: comparedRuns.find((r) => r.pipeline_type === 'hybrid_agentic') || runs.find((r) => r.pipeline_type === 'hybrid_agentic'),
  };

  const fmtPct = (v?: number) => (typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : 'Not run yet');
  const fmtMs = (v?: number) => (typeof v === 'number' ? `${v.toFixed(0)} ms` : '—');

  return (
    <div className="flex-1 bg-[#000000] text-[#F5F5F5]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full space-y-8">
        {/* Header */}
        <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4 pb-6 border-b border-[#303030]">
          <div>
            <h1 className="text-2xl font-bold text-[#F5F5F5] tracking-tight flex items-center gap-2">
              <BarChart3 className="h-6 w-6 text-[#FFD700]" />
              AI Performance Lab
            </h1>
            <p className="text-xs sm:text-sm text-[#B8B8B8] mt-1">
              Reproducible, measured comparisons across Basic Vector, Existing Hybrid RRF, and Improved Hybrid Agentic RAG.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              value={sampleSize}
              onChange={(e) => setSampleSize(Number(e.target.value))}
              className="px-3 py-2 rounded-sm border border-[#303030] text-xs font-semibold text-[#F5F5F5] bg-[#191919] focus:outline-none focus:border-[#FFD700]"
            >
              <option value={3}>Sample: 3 Questions</option>
              <option value={5}>Sample: 5 Questions</option>
              <option value={10}>Sample: 10 Questions</option>
              <option value={25}>Sample: 25 Questions</option>
              <option value={100}>Full Benchmark (100)</option>
            </select>

            <select
              value={selectedPipeline}
              onChange={(e) => setSelectedPipeline(e.target.value)}
              className="px-3 py-2 rounded-sm border border-[#303030] text-xs font-semibold text-[#F5F5F5] bg-[#191919] focus:outline-none focus:border-[#FFD700]"
            >
              <option value="vector_only">Basic Vector Retrieval</option>
              <option value="hybrid_basic">Existing Hybrid (RRF)</option>
              <option value="hybrid_agentic">Improved Hybrid Agentic</option>
            </select>

            <button
              onClick={handleRunEvaluation}
              disabled={isRunning || isComparing}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-sm bg-[#191919] hover:border-[#FFE44D]/60 hover:text-[#FFE44D] border border-[#303030] text-[#F5F5F5] font-semibold text-xs disabled:opacity-50 transition"
            >
              {isRunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 text-[#FFD700]" />}
              <span>Run Selected</span>
            </button>

            <button
              onClick={handleCompareAll}
              disabled={isRunning || isComparing}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-sm bg-[#FFD700] hover:bg-[#FFE44D] text-[#000000] font-semibold text-xs disabled:opacity-50 transition"
            >
              {isComparing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Layers className="h-3.5 w-3.5" />}
              <span>Compare All 3 Pipelines</span>
            </button>
          </div>
        </div>

        {errorMsg && (
          <div className="p-4 rounded-sm bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Measured 3-Way Pipeline Comparison */}
        <div className="p-6 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h2 className="text-sm font-bold text-[#F5F5F5] uppercase tracking-wider flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-[#FFD700]" />
                Pipeline Comparison (Measured Results)
              </h2>
              <p className="text-xs text-[#B8B8B8] mt-0.5">
                Every value below is computed directly from recorded evaluation runs—no estimated or hardcoded scores.
              </p>
            </div>
          </div>

          <div className="border border-[#303030] rounded-sm overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#0B0B0B] border-b border-[#303030] text-[#858585] font-semibold">
                <tr>
                  <th className="p-3.5">Metric</th>
                  <th className="p-3.5">Basic Vector</th>
                  <th className="p-3.5">Existing Hybrid (RRF)</th>
                  <th className="p-3.5 text-[#FFD700]">Improved Hybrid Agentic</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#303030]">
                <tr>
                  <td className="p-3.5 font-medium text-[#F5F5F5]">Answer Correctness</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.vector_only?.metrics?.accuracy)}</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.hybrid_basic?.metrics?.accuracy)}</td>
                  <td className="p-3.5 font-bold text-emerald-400">{fmtPct(latestByPipeline.hybrid_agentic?.metrics?.accuracy)}</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-medium text-[#F5F5F5]">Retrieval Relevance</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.vector_only?.metrics?.retrieval_relevance)}</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.hybrid_basic?.metrics?.retrieval_relevance)}</td>
                  <td className="p-3.5 font-bold text-[#FFD700]">{fmtPct(latestByPipeline.hybrid_agentic?.metrics?.retrieval_relevance)}</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-medium text-[#F5F5F5]">Citation Correctness</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.vector_only?.metrics?.citation_precision)}</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.hybrid_basic?.metrics?.citation_precision)}</td>
                  <td className="p-3.5 font-bold text-[#FFD700]">{fmtPct(latestByPipeline.hybrid_agentic?.metrics?.citation_precision)}</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-medium text-[#F5F5F5]">Unsupported Claim Rate (Lower is better)</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.vector_only?.metrics?.unsupported_claim_rate)}</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.hybrid_basic?.metrics?.unsupported_claim_rate)}</td>
                  <td className="p-3.5 font-bold text-emerald-400">{fmtPct(latestByPipeline.hybrid_agentic?.metrics?.unsupported_claim_rate)}</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-medium text-[#F5F5F5]">Abstention Quality</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.vector_only?.metrics?.abstention_quality)}</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtPct(latestByPipeline.hybrid_basic?.metrics?.abstention_quality)}</td>
                  <td className="p-3.5 font-bold text-emerald-400">{fmtPct(latestByPipeline.hybrid_agentic?.metrics?.abstention_quality)}</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-medium text-[#F5F5F5]">Average Response Latency</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtMs(latestByPipeline.vector_only?.metrics?.avg_latency_ms)}</td>
                  <td className="p-3.5 text-[#B8B8B8]">{fmtMs(latestByPipeline.hybrid_basic?.metrics?.avg_latency_ms)}</td>
                  <td className="p-3.5 font-semibold text-[#F5F5F5]">{fmtMs(latestByPipeline.hybrid_agentic?.metrics?.avg_latency_ms)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        {/* Recorded Runs History */}
        <div className="p-6 rounded-sm bg-[#111111] border border-[#303030] space-y-4">
          <h2 className="text-sm font-bold text-[#F5F5F5] uppercase tracking-wider flex items-center gap-2">
            <Database className="h-4 w-4 text-[#FFD700]" />
            Recorded Evaluation Runs ({runs.length})
          </h2>

          {runs.length === 0 ? (
            <div className="py-8 text-center text-xs text-[#858585]">
              No evaluation runs recorded yet. Click &ldquo;Compare All 3 Pipelines&rdquo; above to generate reproducible measurements.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {runs.slice(0, 9).map((r) => (
                <button
                  type="button"
                  key={r.id}
                  onClick={() => setSelectedRun(r)}
                  className={`text-left p-4 rounded-sm border transition ${
                    selectedRun?.id === r.id
                      ? 'bg-[#191919] border-[#FFD700]'
                      : 'bg-[#191919] border-[#303030] hover:border-[#FFE44D]/60'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-[#F5F5F5] truncate">
                      {PIPELINE_LABELS[r.pipeline_type] || r.pipeline_type}
                    </span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#FFD700]/15 text-[#FFD700] border border-[#FFD700]/30">
                      {r.total_questions} Qs
                    </span>
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-2 text-[11px] text-[#B8B8B8]">
                    <div>
                      <span className="block text-[10px] text-[#858585]">Correct</span>
                      <span className="font-semibold text-emerald-400">{fmtPct(r.metrics?.accuracy)}</span>
                    </div>
                    <div>
                      <span className="block text-[10px] text-[#858585]">Citations</span>
                      <span className="font-semibold text-[#FFD700]">{fmtPct(r.metrics?.citation_precision)}</span>
                    </div>
                    <div>
                      <span className="block text-[10px] text-[#858585]">Latency</span>
                      <span className="font-semibold text-[#F5F5F5]">{fmtMs(r.metrics?.avg_latency_ms)}</span>
                    </div>
                  </div>
                  <div className="mt-2 text-[10px] text-[#858585] flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {new Date(r.created_at).toLocaleString()}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
