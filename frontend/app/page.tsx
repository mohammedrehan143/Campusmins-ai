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
    'How do supplementary lab exam rules work?',
    'Summarize the recently uploaded circulars',
  ];

  return (
    <div className="flex-1 bg-[#050505] text-[#F5F5F5]">
      {/* Hero: Ask CampusMind */}
      <section className="border-b border-[#303030] bg-[#0B0B0B]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 lg:py-16">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#D6B65A]/15 border border-[#D6B65A]/35 text-[#D6B65A] text-xs font-medium mb-4">
              <Sparkles className="h-3.5 w-3.5" />
              <span>BMS Institute of Technology &amp; Management — Student Command Centre</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-[#F5F5F5]">
              Ask CampusMind anything about BMSIT&amp;M
            </h1>
            <p className="mt-3 text-sm sm:text-base text-[#B8B8B8] leading-relaxed">
              Verified answers from official college circulars, autonomous regulations, examination guidelines, and placement rules—with exact PDF page citations.
            </p>

            {/* Central Ask Bar */}
            <form onSubmit={handleAskSubmit} className="mt-6">
              <div className="flex flex-col sm:flex-row gap-2.5 p-2 rounded-sm bg-[#191919] border border-[#303030] focus-within:border-[#D6B65A] transition">
                <div className="flex items-center gap-2.5 flex-1 px-3">
                  <Search className="h-4 w-4 text-[#858585] shrink-0" />
                  <input
                    type="text"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask about attendance, CIE/SEE exams, placements, NSS/NCMC, or hostel rules..."
                    className="w-full bg-transparent text-sm text-[#F5F5F5] placeholder-[#858585] focus:outline-none py-2"
                  />
                </div>
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-sm bg-[#D6B65A] hover:bg-[#E8CA75] text-[#050505] text-sm font-semibold transition shrink-0"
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
                  className="text-xs px-3 py-1.5 rounded-sm bg-[#111111] border border-[#303030] text-[#B8B8B8] hover:text-[#E8CA75] hover:border-[#E8CA75]/60 transition"
                >
                  {prompt}
                </Link>
              ))}
            </div>
          </div>

          {/* Live System Telemetry Strip */}
          <div className="mt-10 grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="p-4 rounded-sm bg-[#111111] border border-[#303030]">
              <div className="text-[11px] font-medium text-[#858585] uppercase tracking-wider">Indexed Documents</div>
              <div className="mt-1 text-2xl font-bold text-[#F5F5F5]">
                {loading ? '—' : indexedDocs.length}
              </div>
              <div className="mt-0.5 text-[11px] text-[#858585]">{documents.length} total uploaded</div>
            </div>
            <div className="p-4 rounded-sm bg-[#111111] border border-[#303030]">
              <div className="text-[11px] font-medium text-[#858585] uppercase tracking-wider">Notices &amp; Circulars</div>
              <div className="mt-1 text-2xl font-bold text-[#D6B65A]">
                {loading ? '—' : noticeDocs.length}
              </div>
              <div className="mt-0.5 text-[11px] text-[#858585]">Active indexed circulars</div>
            </div>
            <Link
              href="/chat"
              className="p-4 rounded-sm bg-[#111111] border border-[#303030] hover:border-[#E8CA75]/60 transition group flex flex-col justify-between"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium text-[#D6B65A] uppercase tracking-wider">AI Chat Assistant</span>
                <MessageSquare className="h-4 w-4 text-[#D6B65A] group-hover:text-[#E8CA75]" />
              </div>
              <div className="mt-2 text-xs font-semibold text-[#F5F5F5] group-hover:text-[#E8CA75] flex items-center gap-1 transition">
                <span>Ask questions with PDF citations</span>
                <ArrowRight className="h-3.5 w-3.5 text-[#D6B65A] group-hover:text-[#E8CA75]" />
              </div>
            </Link>
          </div>
        </div>
      </section>

      {/* Main Command Centre Grid */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
        {loadError && (
          <div className="p-4 rounded-sm bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{loadError}</span>
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center py-16 text-[#B8B8B8] text-sm gap-2">
            <Loader2 className="h-4 w-4 animate-spin text-[#D6B65A]" />
            <span>Loading live institutional records...</span>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              <DashboardSectionCard
                title="Important College Notices"
                icon={Bell}
                accent="text-[#D6B65A]"
                docs={noticeDocs}
                emptyText="No indexed notices or circulars yet."
                askTopic="Summarize the latest college notices and circulars"
              />
              <DashboardSectionCard
                title="Academic Information"
                icon={GraduationCap}
                accent="text-[#D6B65A]"
                docs={academicDocs}
                emptyText="No indexed academic regulations or calendars yet."
                askTopic="Explain the current academic regulations and attendance rules"
              />
              <DashboardSectionCard
                title="Examination Updates"
                icon={BookOpen}
                accent="text-[#D6B65A]"
                docs={examDocs}
                emptyText="No indexed examination guidelines yet."
                askTopic="What are the examination and supplementary exam rules?"
              />
              <DashboardSectionCard
                title="Placement Information"
                icon={Briefcase}
                accent="text-[#D6B65A]"
                docs={placementDocs}
                emptyText="No indexed placement guidelines yet."
                askTopic="What are the campus placement eligibility criteria?"
              />
              <DashboardSectionCard
                title="Departments & Student Resources"
                icon={Building2}
                accent="text-[#D6B65A]"
                docs={resourceDocs}
                emptyText="No indexed department, library, hostel, or scholarship docs yet."
                askTopic="What student resources, hostel, and library rules are available?"
              />
              {/* Official BMSIT Reference Card */}
              <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <h2 className="text-sm font-bold text-[#F5F5F5] flex items-center gap-2">
                      <Library className="h-4 w-4 text-[#D6B65A]" />
                      <span>BMSIT&amp;M Knowledge Taxonomy</span>
                    </h2>
                    <span className="text-[11px] text-[#858585]">{categories.filter((c) => c.indexed_count > 0).length}/{categories.length || 19} active</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {categories.slice(0, 12).map((cat) => (
                      <span
                        key={cat.id}
                        className={`text-[11px] px-2 py-0.5 rounded-sm border ${
                          cat.indexed_count > 0
                            ? 'bg-[#D6B65A]/15 border-[#D6B65A]/40 text-[#D6B65A]'
                            : 'bg-[#191919] border-[#303030] text-[#858585]'
                        }`}
                      >
                        {cat.label} {cat.indexed_count > 0 ? `(${cat.indexed_count})` : ''}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-[#303030] flex items-center justify-between text-xs">
                  <a
                    href="https://bmsit.ac.in/"
                    target="_blank"
                    rel="noreferrer"
                    className="text-[#B8B8B8] hover:text-[#E8CA75] inline-flex items-center gap-1 transition"
                  >
                    <span>Official bmsit.ac.in</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  <Link href="/chat" className="text-[#D6B65A] hover:text-[#E8CA75] font-semibold inline-flex items-center gap-1 transition">
                    <span>Open AI Chat</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            </div>

            {/* Recently Uploaded Documents */}
            <div className="p-6 rounded-sm bg-[#111111] border border-[#303030]">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-base font-bold text-[#F5F5F5] flex items-center gap-2">
                    <FileText className="h-4 w-4 text-[#D6B65A]" />
                    <span>Recently Uploaded Documents</span>
                  </h2>
                  <p className="text-xs text-[#B8B8B8] mt-0.5">
                    Live institutional documents from the CampusMind repository
                  </p>
                </div>
                <Link
                  href="/chat"
                  className="text-xs font-semibold text-[#D6B65A] hover:text-[#E8CA75] inline-flex items-center gap-1 transition"
                >
                  <span>Query in Chat</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {recentDocs.length === 0 ? (
                <div className="py-8 text-center text-xs text-[#858585]">
                  No documents have been uploaded yet.
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {recentDocs.map((doc) => (
                    <Link
                      key={doc.id}
                      href={`/chat?q=${encodeURIComponent(`Summarize ${doc.title}`)}`}
                      className="p-3.5 rounded-sm bg-[#191919] border border-[#303030] hover:border-[#E8CA75]/60 transition flex flex-col justify-between gap-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-[#F5F5F5] truncate">{doc.title}</div>
                          <div className="text-[11px] text-[#858585] truncate mt-0.5">{doc.filename}</div>
                        </div>
                        <span
                          className={`text-[10px] font-semibold px-2 py-0.5 rounded-full shrink-0 ${
                            doc.processing_status === 'indexed'
                              ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                              : doc.processing_status === 'failed'
                              ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                              : 'bg-[#D6B65A]/15 text-[#D6B65A] border border-[#D6B65A]/30'
                          }`}
                        >
                          {doc.processing_status}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-[#B8B8B8] pt-2 border-t border-[#303030]">
                        <span className="capitalize">{doc.document_category.replace(/_/g, ' ')}</span>
                        <span className="text-[#858585]">{doc.page_count || 0}p • {doc.academic_year}</span>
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
    <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-bold text-[#F5F5F5] flex items-center gap-2">
            <Icon className={`h-4 w-4 ${accent}`} />
            <span>{title}</span>
          </h2>
          <span className="text-[11px] font-medium text-[#858585]">{docs.length} docs</span>
        </div>

        {docs.length === 0 ? (
          <div className="py-5 px-3 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#858585]">
            {emptyText}
          </div>
        ) : (
          <ul className="space-y-2">
            {docs.slice(0, 3).map((d) => (
              <li key={d.id}>
                <Link
                  href={`/chat?q=${encodeURIComponent(`What are the key details in ${d.title}?`)}`}
                  className="block p-2.5 rounded-sm bg-[#191919] border border-[#303030] hover:border-[#E8CA75]/60 transition"
                >
                  <div className="text-xs font-medium text-[#F5F5F5] truncate">{d.title}</div>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-[#858585]">
                    <span>{d.academic_year} • v{d.version}</span>
                    <span className="inline-flex items-center gap-1 text-[#D6B65A]">
                      <CheckCircle2 className="h-3 w-3" /> {d.page_count || 0}p
                    </span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-4 pt-3 border-t border-[#303030] flex justify-end">
        <Link
          href={`/chat?q=${encodeURIComponent(askTopic)}`}
          className="text-xs font-semibold text-[#D6B65A] hover:text-[#E8CA75] inline-flex items-center gap-1 transition"
        >
          <span>Ask about this</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>
    </div>
  );
}
