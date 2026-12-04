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
import { DEMO_QUESTION_CATEGORIES } from '@/lib/demoQuestions';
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
  const [activeDemoCategory, setActiveDemoCategory] = useState<string>(DEMO_QUESTION_CATEGORIES[0].id);

  // Left-to-right typing animation state
  const fullHeadline = 'Accurate, evidence-grounded answers across all college documents.';
  const fullSubtitle =
    'CampusMind AI turns academic regulations, placement policies, exam circulars, and handbooks into an auditable, multi-hop reasoning knowledge platform with page-level citations.';
  const [typedHeadlineLen, setTypedHeadlineLen] = useState(0);
  const [typedSubtitleLen, setTypedSubtitleLen] = useState(0);

  useEffect(() => {
    const headlineTimer = setInterval(() => {
      setTypedHeadlineLen((prev) => {
        if (prev >= fullHeadline.length) {
          clearInterval(headlineTimer);
          return prev;
        }
        return prev + 1;
      });
    }, 22);

    const subtitleDelay = setTimeout(() => {
      const subTimer = setInterval(() => {
        setTypedSubtitleLen((prev) => {
          if (prev >= fullSubtitle.length) {
            clearInterval(subTimer);
            return prev;
          }
          return prev + 2;
        });
      }, 14);
      return () => clearInterval(subTimer);
    }, 550);

    return () => {
      clearInterval(headlineTimer);
      clearTimeout(subtitleDelay);
    };
  }, []);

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

  const typedHeadline = fullHeadline.slice(0, typedHeadlineLen);
  const isHeadlineDone = typedHeadlineLen >= fullHeadline.length;
  const typedSubtitle = fullSubtitle.slice(0, typedSubtitleLen);
  const isSubtitleDone = typedSubtitleLen >= fullSubtitle.length;

  // Split typed headline into the 3 visual lines matching the hero layout
  const seg1End = 'Accurate, evidence-grounded '.length;
  const seg2End = 'Accurate, evidence-grounded answers across '.length;
  const seg3End = 'Accurate, evidence-grounded answers across all college '.length;

  const line1 = typedHeadline.slice(0, seg1End);
  const line2Prefix = typedHeadline.slice(seg1End, seg2End);
  const line2Muted = typedHeadline.slice(seg2End, seg3End);
  const line3 = typedHeadline.slice(seg3End);

  return (
    <div className="flex-1 bg-[#000000] text-[#F5F5F5]">
      {/* Hero: Full-bleed dark light-wave background matching reference */}
      <section
        className="relative min-h-[calc(100vh-4rem)] flex flex-col justify-between border-b border-[#303030] bg-[#000000] bg-cover bg-center bg-no-repeat overflow-hidden"
        style={{ backgroundImage: "url('/hero-bg.png')" }}
      >
        <div className="absolute inset-0 bg-gradient-to-b from-[#000000]/40 via-transparent to-[#000000]/90 pointer-events-none" />

        <div className="relative z-10 max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 pt-14 sm:pt-20 pb-10 flex-1 flex flex-col items-center justify-center text-center">
          {/* Top Pill Badge */}
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-[#111111]/85 border border-[#303030] text-[#F5F5F5] text-xs font-serif italic tracking-wide mb-8 shadow-lg">
            <Sparkles className="h-3.5 w-3.5 text-[#FFD700]" />
            <span>Agentic College Knowledge Intelligence Platform</span>
          </div>

          {/* Left-to-Right Typing Serif Headline */}
          <h1 className="font-serif italic text-4xl sm:text-5xl md:text-6xl lg:text-[4.25rem] font-medium tracking-tight leading-[1.1] text-[#F5F5F5] max-w-4xl min-h-[10.5rem] sm:min-h-[12.5rem]">
            <span>{line1}</span>
            {typedHeadlineLen > seg1End && <br />}
            <span>{line2Prefix}</span>
            <span className="text-[#858585]">{line2Muted}</span>
            {typedHeadlineLen > seg3End && <br />}
            <span className="relative inline-block">
              <span>{line3}</span>
              {isHeadlineDone && (
                <svg
                  viewBox="0 0 260 16"
                  fill="none"
                  className="absolute -bottom-2 left-0 w-full h-3 text-[#F5F5F5]"
                  preserveAspectRatio="none"
                >
                  <path
                    d="M3 11C65 4 195 3 257 9"
                    stroke="currentColor"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                  />
                </svg>
              )}
            </span>
            {!isHeadlineDone && (
              <span className="inline-block w-[2px] h-[0.9em] bg-[#FFD700] ml-1 align-middle animate-pulse" />
            )}
          </h1>

          {/* Left-to-Right Typing Subtitle */}
          <p className="mt-7 font-serif italic text-sm sm:text-base md:text-lg text-[#B8B8B8] leading-relaxed max-w-2xl min-h-[3.5rem]">
            {typedSubtitle}
            {isHeadlineDone && !isSubtitleDone && (
              <span className="inline-block w-[2px] h-[1em] bg-[#FFD700] ml-0.5 align-middle animate-pulse" />
            )}
          </p>

          {/* 3 Centered CTA Pill Buttons */}
          <div className="mt-9 flex flex-wrap items-center justify-center gap-3.5">
            <Link
              href="/chat"
              className="inline-flex items-center gap-2.5 px-6 py-3 rounded-full bg-[#F5F5F5] hover:bg-[#FFE44D] text-[#000000] font-serif italic font-semibold text-sm transition shadow-[0_0_28px_rgba(245,245,245,0.28)]"
            >
              <MessageSquare className="h-4 w-4" />
              <span>Launch AI Chat</span>
              <ArrowRight className="h-4 w-4" />
            </Link>

            <a
              href="#repository"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-[#111111]/85 border border-[#303030] text-[#F5F5F5] hover:border-[#FFE44D]/60 hover:text-[#FFE44D] font-serif italic text-sm transition"
            >
              <BookOpen className="h-4 w-4 text-[#B8B8B8]" />
              <span>Explore Repository</span>
            </a>

            <Link
              href="/policies"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-[#111111]/85 border border-[#303030] text-[#F5F5F5] hover:border-[#FFE44D]/60 hover:text-[#FFE44D] font-serif italic text-sm transition"
            >
              <Scale className="h-4 w-4 text-[#B8B8B8]" />
              <span>Policy Auditing</span>
            </Link>
          </div>
        </div>

        {/* Bottom Feature Strip */}
        <div className="relative z-10 max-w-6xl mx-auto w-full px-4 sm:px-6 lg:px-8 pb-8">
          <div className="pt-6 border-t border-[#303030]/80 grid grid-cols-2 lg:grid-cols-4 gap-4 text-xs sm:text-sm font-serif italic text-[#B8B8B8]">
            <div className="flex items-center justify-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-[#F5F5F5] shrink-0" />
              <span>Zero Hallucination Policy</span>
            </div>
            <div className="flex items-center justify-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-[#F5F5F5] shrink-0" />
              <span>Page-Level Provenance</span>
            </div>
            <div className="flex items-center justify-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-[#F5F5F5] shrink-0" />
              <span>Multi-Hop Reasoning</span>
            </div>
            <div className="flex items-center justify-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-[#F5F5F5] shrink-0" />
              <span>Audit-Ready Conflict Flagging</span>
            </div>
          </div>
        </div>
      </section>

      {/* Ask Bar & Live Command Centre Grid */}
      <section id="repository" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 space-y-8">
        {/* Quick Search & Telemetry */}
        <div className="p-6 rounded-sm bg-[#0B0B0B] border border-[#303030] space-y-6">
          <form onSubmit={handleAskSubmit}>
            <div className="flex flex-col sm:flex-row gap-2.5 p-2 rounded-sm bg-[#191919] border border-[#303030] focus-within:border-[#FFD700] transition">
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
                className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-sm bg-[#FFD700] hover:bg-[#FFE44D] text-[#000000] text-sm font-semibold transition shrink-0"
              >
                <MessageSquare className="h-4 w-4" />
                <span>Ask CampusMind</span>
              </button>
            </div>
          </form>

          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-[#FFD700]">
                Try asking
              </span>
              <div className="flex flex-wrap gap-1.5">
                {DEMO_QUESTION_CATEGORIES.map((cat) => (
                  <button
                    type="button"
                    key={cat.id}
                    onClick={() => setActiveDemoCategory(cat.id)}
                    className={`px-2.5 py-1 rounded-sm text-[11px] font-semibold transition ${
                      activeDemoCategory === cat.id
                        ? 'bg-[#FFD700] text-[#000000]'
                        : 'bg-[#111111] border border-[#303030] text-[#B8B8B8] hover:border-[#FFE44D]/60 hover:text-[#FFE44D]'
                    }`}
                  >
                    {cat.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {(DEMO_QUESTION_CATEGORIES.find((c) => c.id === activeDemoCategory) || DEMO_QUESTION_CATEGORIES[0]).questions.map(
                (prompt) => (
                  <Link
                    key={prompt}
                    href={`/chat?q=${encodeURIComponent(prompt)}`}
                    className="text-xs px-3 py-1.5 rounded-sm bg-[#111111] border border-[#303030] text-[#B8B8B8] hover:text-[#FFE44D] hover:border-[#FFE44D]/60 transition"
                  >
                    {prompt}
                  </Link>
                )
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="p-4 rounded-sm bg-[#111111] border border-[#303030]">
              <div className="text-[11px] font-medium text-[#858585] uppercase tracking-wider">Indexed Documents</div>
              <div className="mt-1 text-2xl font-bold text-[#F5F5F5]">
                {loading ? '—' : indexedDocs.length}
              </div>
              <div className="mt-0.5 text-[11px] text-[#858585]">{documents.length} total uploaded</div>
            </div>
            <div className="p-4 rounded-sm bg-[#111111] border border-[#303030]">
              <div className="text-[11px] font-medium text-[#858585] uppercase tracking-wider">Notices &amp; Circulars</div>
              <div className="mt-1 text-2xl font-bold text-[#FFD700]">
                {loading ? '—' : noticeDocs.length}
              </div>
              <div className="mt-0.5 text-[11px] text-[#858585]">Active indexed circulars</div>
            </div>
            <Link
              href="/chat"
              className="p-4 rounded-sm bg-[#111111] border border-[#303030] hover:border-[#FFE44D]/60 transition group flex flex-col justify-between"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium text-[#FFD700] uppercase tracking-wider">AI Chat Assistant</span>
                <MessageSquare className="h-4 w-4 text-[#FFD700] group-hover:text-[#FFE44D]" />
              </div>
              <div className="mt-2 text-xs font-semibold text-[#F5F5F5] group-hover:text-[#FFE44D] flex items-center gap-1 transition">
                <span>Ask questions with PDF citations</span>
                <ArrowRight className="h-3.5 w-3.5 text-[#FFD700] group-hover:text-[#FFE44D]" />
              </div>
            </Link>
          </div>
        </div>
        {loadError && (
          <div className="p-4 rounded-sm bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{loadError}</span>
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center py-16 text-[#B8B8B8] text-sm gap-2">
            <Loader2 className="h-4 w-4 animate-spin text-[#FFD700]" />
            <span>Loading live institutional records...</span>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              <DashboardSectionCard
                title="Important College Notices"
                icon={Bell}
                accent="text-[#FFD700]"
                docs={noticeDocs}
                emptyText="No indexed notices or circulars yet."
                askTopic="Summarize the latest college notices and circulars"
              />
              <DashboardSectionCard
                title="Academic Information"
                icon={GraduationCap}
                accent="text-[#FFD700]"
                docs={academicDocs}
                emptyText="No indexed academic regulations or calendars yet."
                askTopic="Explain the current academic regulations and attendance rules"
              />
              <DashboardSectionCard
                title="Examination Updates"
                icon={BookOpen}
                accent="text-[#FFD700]"
                docs={examDocs}
                emptyText="No indexed examination guidelines yet."
                askTopic="What are the examination and supplementary exam rules?"
              />
              <DashboardSectionCard
                title="Placement Information"
                icon={Briefcase}
                accent="text-[#FFD700]"
                docs={placementDocs}
                emptyText="No indexed placement guidelines yet."
                askTopic="What are the campus placement eligibility criteria?"
              />
              <DashboardSectionCard
                title="Departments & Student Resources"
                icon={Building2}
                accent="text-[#FFD700]"
                docs={resourceDocs}
                emptyText="No indexed department, library, hostel, or scholarship docs yet."
                askTopic="What student resources, hostel, and library rules are available?"
              />
              {/* Official BMSIT Reference Card */}
              <div className="p-5 rounded-sm bg-[#111111] border border-[#303030] flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <h2 className="text-sm font-bold text-[#F5F5F5] flex items-center gap-2">
                      <Library className="h-4 w-4 text-[#FFD700]" />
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
                            ? 'bg-[#FFD700]/15 border-[#FFD700]/40 text-[#FFD700]'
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
                    className="text-[#B8B8B8] hover:text-[#FFE44D] inline-flex items-center gap-1 transition"
                  >
                    <span>Official bmsit.ac.in</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  <Link href="/chat" className="text-[#FFD700] hover:text-[#FFE44D] font-semibold inline-flex items-center gap-1 transition">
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
                    <FileText className="h-4 w-4 text-[#FFD700]" />
                    <span>Recently Uploaded Documents</span>
                  </h2>
                  <p className="text-xs text-[#B8B8B8] mt-0.5">
                    Live institutional documents from the CampusMind repository
                  </p>
                </div>
                <Link
                  href="/chat"
                  className="text-xs font-semibold text-[#FFD700] hover:text-[#FFE44D] inline-flex items-center gap-1 transition"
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
                      className="p-3.5 rounded-sm bg-[#191919] border border-[#303030] hover:border-[#FFE44D]/60 transition flex flex-col justify-between gap-2"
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
                              : 'bg-[#FFD700]/15 text-[#FFD700] border border-[#FFD700]/30'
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
                  className="block p-2.5 rounded-sm bg-[#191919] border border-[#303030] hover:border-[#FFE44D]/60 transition"
                >
                  <div className="text-xs font-medium text-[#F5F5F5] truncate">{d.title}</div>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-[#858585]">
                    <span>{d.academic_year} • v{d.version}</span>
                    <span className="inline-flex items-center gap-1 text-[#FFD700]">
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
          className="text-xs font-semibold text-[#FFD700] hover:text-[#FFE44D] inline-flex items-center gap-1 transition"
        >
          <span>Ask about this</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>
    </div>
  );
}
