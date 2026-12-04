'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  MessageSquare,
  Scale,
  BookOpen,
  Briefcase,
  Bell,
  GraduationCap,
  FileText,
  Search,
  ArrowRight,
  Clock,
  CheckCircle2,
  AlertTriangle,
  Building2,
  Library,
  Sparkles,
  Loader2,
  ExternalLink
} from 'lucide-react';
import { api } from '@/lib/api';
import { CollegeDocument, PolicyConflict } from '@/types';

interface KnowledgeCategorySummary {
  id: string;
  label: string;
  document_count: number;
  indexed_count: number;
}

export default function StudentCommandCentre() {
  const router = useRouter();
  const [question, setQuestion] = useState('');
  const [documents, setDocuments] = useState<CollegeDocument[]>([]);
  const [conflicts, setConflicts] = useState<PolicyConflict[]>([]);
  const [categories, setCategories] = useState<KnowledgeCategorySummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function loadDashboard() {
      setLoading(true);
      setLoadError(null);
      try {
        const [docs, cfs, cats] = await Promise.all([
          api.listDocuments(),
          api.listConflicts(),
          api.getKnowledgeCategories(),
        ]);
        if (!active) return;
        setDocuments(Array.isArray(docs) ? docs : []);
        setConflicts(Array.isArray(cfs) ? cfs : []);
        setCategories(Array.isArray(cats) ? cats : []);
      } catch (err: any) {
        if (!active) return;
        setLoadError(err?.message || 'Unable to reach CampusMind backend.');
      } finally {
        if (active) setLoading(false);
      }
    }
    loadDashboard();
    return () => {
      active = false;
    };
  }, []);

  const handleAskSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;
    router.push(`/chat?q=${encodeURIComponent(trimmed)}`);
  };

  const indexedDocs = documents.filter((d) => d.processing_status === 'indexed');
  const noticeDocs = indexedDocs.filter((d) => d.document_category === 'circulars');
  const academicDocs = indexedDocs.filter((d) =>
    ['academic_regulations', 'academic_calendar', 'admissions', 'academic_programmes', 'attendance_policies'].includes(d.document_category)
  );
  const examDocs = indexedDocs.filter((d) => d.document_category === 'examination');
  const placementDocs = indexedDocs.filter((d) => d.document_category === 'placements');
  const resourceDocs = indexedDocs.filter((d) =>
    ['departments', 'faculty', 'library', 'hostel', 'transport', 'scholarships', 'clubs_activities', 'college_profile', 'contact_info'].includes(d.document_category)
  );
  const recentDocs = documents.slice(0, 6);

  const quickPrompts = [
    'What is the minimum attendance requirement for semester exams?',
    'Am I eligible for placements with 1 active backlog?',
    'Compare old and new attendance circulars',
    'How do supplementary lab exam rules work?',
  ];

  return (
    <div className="flex-1 bg-[#0B1120] text-slate-100">
      {/* Hero: Ask CampusMind */}
      <section className="border-b border-slate-800/80 bg-gradient-to-b from-[#0F172A] to-[#0B1120]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 lg:py-16">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-sky-500/10 border border-sky-400/25 text-sky-300 text-xs font-medium mb-4">
              <Sparkles className="h-3.5 w-3.5" />
              <span>BMS Institute of Technology &amp; Management — Student Command Centre</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
              Ask CampusMind anything about BMSIT&amp;M
            </h1>
            <p className="mt-3 text-sm sm:text-base text-slate-400 leading-relaxed">
              Verified answers from official college circulars, autonomous regulations, examination guidelines, and placement rules—with exact PDF page citations.
            </p>

            {/* Central Ask Bar */}
            <form onSubmit={handleAskSubmit} className="mt-6">
              <div className="flex flex-col sm:flex-row gap-2.5 p-2 rounded-2xl bg-[#111827] border border-slate-700/80 focus-within:border-sky-500/60 transition shadow-lg">
                <div className="flex items-center gap-2.5 flex-1 px-3">
                  <Search className="h-4 w-4 text-slate-400 shrink-0" />
                  <input
                    type="text"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask about attendance, CIE/SEE exams, placements, NSS/NCMC, or hostel rules..."
                    className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none py-2"
                  />
                </div>
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-sm font-semibold transition shrink-0"
                >
                  <MessageSquare className="h-4 w-4" />
                  <span>Ask CampusMind</span>
                </button>
              </div>
            </form>

            {/* Quick Prompts */}
            <div className="mt-4 flex flex-wrap gap-2">
              {quickPrompts.map((prompt) => (
                <Link
                  key={prompt}
                  href={`/chat?q=${encodeURIComponent(prompt)}`}
                  className="text-xs px-3 py-1.5 rounded-lg bg-slate-900/90 border border-slate-800 text-slate-300 hover:text-sky-300 hover:border-sky-500/40 transition"
                >
                  {prompt}
                </Link>
              ))}
            </div>
          </div>

          {/* Live System Telemetry Strip */}
          <div className="mt-10 grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-4 rounded-xl bg-[#111827] border border-slate-800">
              <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider">Indexed Documents</div>
              <div className="mt-1 text-2xl font-bold text-white">
                {loading ? '—' : indexedDocs.length}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">{documents.length} total uploaded</div>
            </div>
            <div className="p-4 rounded-xl bg-[#111827] border border-slate-800">
              <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider">Notices &amp; Circulars</div>
              <div className="mt-1 text-2xl font-bold text-sky-400">
                {loading ? '—' : noticeDocs.length}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">Active indexed circulars</div>
            </div>
            <div className="p-4 rounded-xl bg-[#111827] border border-slate-800">
              <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider">Policy Conflicts</div>
              <div className="mt-1 text-2xl font-bold text-amber-400">
                {loading ? '—' : conflicts.filter((c) => c.review_status === 'pending').length}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">Pending review</div>
            </div>
            <Link
              href="/policies"
              className="p-4 rounded-xl bg-[#111827] border border-slate-800 hover:border-indigo-500/50 transition group flex flex-col justify-between"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium text-indigo-300 uppercase tracking-wider">Policy Intelligence</span>
                <Scale className="h-4 w-4 text-indigo-400 group-hover:scale-110 transition-transform" />
              </div>
              <div className="mt-2 text-xs font-semibold text-slate-200 flex items-center gap-1">
                <span>Compare two circulars</span>
                <ArrowRight className="h-3.5 w-3.5 text-indigo-400" />
              </div>
            </Link>
          </div>
        </div>
      </section>

      {/* Main Command Centre Grid */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
        {loadError && (
          <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{loadError}</span>
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center py-16 text-slate-400 text-sm gap-2">
            <Loader2 className="h-4 w-4 animate-spin text-sky-400" />
            <span>Loading live institutional records...</span>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              <DashboardSectionCard
                title="Important College Notices"
                icon={Bell}
                accent="text-sky-400"
                docs={noticeDocs}
                emptyText="No indexed notices or circulars yet."
                askTopic="Summarize the latest college notices and circulars"
              />
              <DashboardSectionCard
                title="Academic Information"
                icon={GraduationCap}
                accent="text-emerald-400"
                docs={academicDocs}
                emptyText="No indexed academic regulations or calendars yet."
                askTopic="Explain the current academic regulations and attendance rules"
              />
              <DashboardSectionCard
                title="Examination Updates"
                icon={BookOpen}
                accent="text-indigo-400"
                docs={examDocs}
                emptyText="No indexed examination guidelines yet."
                askTopic="What are the examination and supplementary exam rules?"
              />
              <DashboardSectionCard
                title="Placement Information"
                icon={Briefcase}
                accent="text-amber-400"
                docs={placementDocs}
                emptyText="No indexed placement guidelines yet."
                askTopic="What are the campus placement eligibility criteria?"
              />
              <DashboardSectionCard
                title="Departments & Student Resources"
                icon={Building2}
                accent="text-cyan-400"
                docs={resourceDocs}
                emptyText="No indexed department, library, hostel, or scholarship docs yet."
                askTopic="What student resources, hostel, and library rules are available?"
              />
              {/* Official BMSIT Reference Card */}
              <div className="p-5 rounded-2xl bg-[#111827] border border-slate-800 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <h2 className="text-sm font-bold text-white flex items-center gap-2">
                      <Library className="h-4 w-4 text-sky-400" />
                      <span>BMSIT&amp;M Knowledge Taxonomy</span>
                    </h2>
                    <span className="text-[11px] text-slate-400">{categories.filter((c) => c.indexed_count > 0).length}/{categories.length || 19} active</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {categories.slice(0, 12).map((cat) => (
                      <span
                        key={cat.id}
                        className={`text-[11px] px-2 py-0.5 rounded-md border ${
                          cat.indexed_count > 0
                            ? 'bg-sky-500/10 border-sky-500/30 text-sky-300'
                            : 'bg-slate-900 border-slate-800 text-slate-500'
                        }`}
                      >
                        {cat.label} {cat.indexed_count > 0 ? `(${cat.indexed_count})` : ''}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-800 flex items-center justify-between text-xs">
                  <a
                    href="https://bmsit.ac.in/"
                    target="_blank"
                    rel="noreferrer"
                    className="text-slate-400 hover:text-sky-300 inline-flex items-center gap-1 transition"
                  >
                    <span>Official bmsit.ac.in</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  <Link href="/chat" className="text-sky-400 hover:text-sky-300 font-semibold inline-flex items-center gap-1">
                    <span>Open AI Chat</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            </div>

            {/* Recently Uploaded Documents */}
            <div className="p-6 rounded-2xl bg-[#111827] border border-slate-800">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <FileText className="h-4 w-4 text-sky-400" />
                    <span>Recently Uploaded Documents</span>
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Live institutional documents from the CampusMind repository
                  </p>
                </div>
                <Link
                  href="/chat"
                  className="text-xs font-semibold text-sky-400 hover:text-sky-300 inline-flex items-center gap-1"
                >
                  <span>Query in Chat</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {recentDocs.length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-500">
                  No documents have been uploaded yet.
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {recentDocs.map((doc) => (
                    <Link
                      key={doc.id}
                      href={`/chat?q=${encodeURIComponent(`Summarize ${doc.title}`)}`}
                      className="p-3.5 rounded-xl bg-slate-900/70 border border-slate-800 hover:border-slate-600 transition flex flex-col justify-between gap-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-slate-100 truncate">{doc.title}</div>
                          <div className="text-[11px] text-slate-500 truncate mt-0.5">{doc.filename}</div>
                        </div>
                        <span
                          className={`text-[10px] font-semibold px-2 py-0.5 rounded-full shrink-0 ${
                            doc.processing_status === 'indexed'
                              ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                              : doc.processing_status === 'failed'
                              ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                              : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                          }`}
                        >
                          {doc.processing_status}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-slate-400 pt-2 border-t border-slate-800/80">
                        <span className="capitalize">{doc.document_category.replace(/_/g, ' ')}</span>
                        <span>{doc.page_count || 0}p • {doc.academic_year}</span>
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </section>
    </div>
  );
}

function DashboardSectionCard({
  title,
  icon: Icon,
  accent,
  docs,
  emptyText,
  askTopic,
}: {
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
  docs: CollegeDocument[];
  emptyText: string;
  askTopic: string;
}) {
  return (
    <div className="p-5 rounded-2xl bg-[#111827] border border-slate-800 flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <Icon className={`h-4 w-4 ${accent}`} />
            <span>{title}</span>
          </h2>
          <span className="text-[11px] font-medium text-slate-400">{docs.length} docs</span>
        </div>

        {docs.length === 0 ? (
          <div className="py-5 px-3 rounded-xl bg-slate-900/50 border border-slate-800/80 text-xs text-slate-500">
            {emptyText}
          </div>
        ) : (
          <ul className="space-y-2">
            {docs.slice(0, 3).map((d) => (
              <li key={d.id}>
                <Link
                  href={`/chat?q=${encodeURIComponent(`What are the key details in ${d.title}?`)}`}
                  className="block p-2.5 rounded-xl bg-slate-900/70 border border-slate-800/80 hover:border-slate-600 transition"
                >
                  <div className="text-xs font-medium text-slate-200 truncate">{d.title}</div>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-slate-500">
                    <span>{d.academic_year} • v{d.version}</span>
                    <span className="inline-flex items-center gap-1 text-emerald-400">
                      <CheckCircle2 className="h-3 w-3" /> {d.page_count || 0}p
                    </span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-4 pt-3 border-t border-slate-800 flex justify-end">
        <Link
          href={`/chat?q=${encodeURIComponent(askTopic)}`}
          className="text-xs font-semibold text-sky-400 hover:text-sky-300 inline-flex items-center gap-1"
        >
          <span>Ask about this</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>
    </div>
  );
}
