import Link from 'next/link';
import {
  MessageSquare,
  BookOpen,
  Scale,
  ShieldCheck,
  CheckCircle2,
  FileCheck,
  Search,
  Sparkles,
  ArrowRight,
  GitBranch,
  Layers,
  AlertTriangle
} from 'lucide-react';

export default function LandingPage() {
  const capabilities = [
    {
      title: "Hybrid Vector + Keyword Search",
      desc: "Combines dense vector embeddings with PostgreSQL Full-Text Search via Reciprocal Rank Fusion (RRF) for pinpoint accuracy.",
      icon: Search,
      badge: "Retrieval"
    },
    {
      title: "Multi-Document Reasoning",
      desc: "Synthesizes complex institutional rules spanning attendance regulations, placement criteria, and examination guidelines simultaneously.",
      icon: GitBranch,
      badge: "LangGraph Agent"
    },
    {
      title: "Page-Level Grounded Citations",
      desc: "Every factual answer includes clickable provenance links showing document title, page number, and exact extracted clauses.",
      icon: FileCheck,
      badge: "Trust & Safety"
    },
    {
      title: "Policy Conflict Detection",
      desc: "Automatically detects contradictory policies across department notices and differing academic years, flagging supersessions.",
      icon: Scale,
      badge: "Intelligence"
    },
    {
      title: "Honest Abstention",
      desc: "Refuses to invent information when evidence is lacking, preventing hallucinations on admissions, dates, or non-existent rules.",
      icon: AlertTriangle,
      badge: "Hallucination Defense"
    },
    {
      title: "Structure-Aware Ingestion",
      desc: "Extracts multi-format documents (PDF, DOCX, XLSX, CSV) preserving headers, tables, and page boundaries.",
      icon: Layers,
      badge: "Ingestion Engine"
    }
  ];

  const demoQueries = [
    "Am I eligible for placements if my attendance is 72% and I have one active backlog?",
    "What is the condonation limit for attendance on medical grounds?",
    "Does the 2024 handbook or 2026 regulation govern minimum passing CGPA?",
    "What is the fee for parking a helicopter on campus? (Abstention Test)"
  ];

  return (
    <div className="flex-1 flex flex-col">
      {/* Hero Section */}
      <section className="relative overflow-hidden pt-12 pb-20 border-b border-slate-200 bg-gradient-to-b from-white via-slate-50/50 to-slate-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-indigo-50 border border-indigo-200 text-xs font-semibold text-indigo-700 mb-6">
            <Sparkles className="h-3.5 w-3.5" />
            Agentic College Knowledge Intelligence Platform
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold text-slate-900 tracking-tight max-w-4xl mx-auto">
            Accurate, evidence-grounded answers across <span className="text-indigo-600">all college documents</span>.
          </h1>

          <p className="mt-6 text-lg sm:text-xl text-slate-600 max-w-2xl mx-auto leading-relaxed">
            CampusMind AI turns academic regulations, placement policies, exam circulars, and handbooks into an auditable, multi-hop reasoning knowledge platform with page-level citations.
          </p>

          <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              href="/chat"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-indigo-600 text-white font-semibold text-sm shadow-sm hover:bg-indigo-700 transition"
            >
              <MessageSquare className="h-4 w-4" />
              Launch AI Chat
              <ArrowRight className="h-4 w-4 ml-1" />
            </Link>
            <Link
              href="/documents"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-white border border-slate-300 text-slate-700 font-semibold text-sm hover:bg-slate-50 transition shadow-sm"
            >
              <BookOpen className="h-4 w-4" />
              Explore Documents
            </Link>
          </div>

          {/* Sample Query Prompts */}
          <div className="mt-12 max-w-3xl mx-auto">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">
              Try asking questions like:
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left">
              {demoQueries.map((q, i) => (
                <Link
                  key={i}
                  href={`/chat?q=${encodeURIComponent(q)}`}
                  className="p-3 rounded-lg bg-white border border-slate-200 text-xs text-slate-700 hover:border-indigo-300 hover:text-indigo-600 transition shadow-sm flex items-center justify-between"
                >
                  <span className="truncate">{q}</span>
                  <ArrowRight className="h-3 w-3 text-slate-400 shrink-0 ml-2" />
                </Link>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Core Capabilities */}
      <section className="py-16 bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">
              Engineered for Institutional Trust
            </h2>
            <p className="mt-2 text-slate-600 text-sm sm:text-base">
              A high-precision architecture designed to solve the limitations of standard PDF chatbots.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {capabilities.map((c, i) => {
              const Icon = c.icon;
              return (
                <div
                  key={i}
                  className="p-6 rounded-2xl border border-slate-200 bg-slate-50/60 hover:bg-white hover:border-indigo-200 transition duration-150 shadow-sm flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <div className="h-10 w-10 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600">
                        <Icon className="h-5 w-5" />
                      </div>
                      <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-slate-200/70 text-slate-700">
                        {c.badge}
                      </span>
                    </div>
                    <h3 className="font-semibold text-base text-slate-900 mb-2">{c.title}</h3>
                    <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">{c.desc}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>
    </div>
  );
}
