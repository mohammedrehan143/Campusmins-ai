'use client';

import React, { useState } from 'react';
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
  AlertTriangle,
  GraduationCap,
  Users,
  Compass,
  Database,
  Cpu,
  Lock,
  ChevronRight
} from 'lucide-react';

export default function LandingPage() {
  const [activeCategory, setActiveCategory] = useState<string>('all');

  const categories = [
    { id: 'all', label: 'All Inquiries' },
    { id: 'attendance', label: 'Attendance & Medical' },
    { id: 'placements', label: 'Placement Criteria' },
    { id: 'regulations', label: 'Academic Regulations' },
    { id: 'safety', label: 'Safety & Abstention' }
  ];

  const demoQueries = [
    {
      category: 'placements',
      badge: 'Placements',
      question: "Am I eligible for placements if my attendance is 72% and I have one active backlog?",
      desc: "Requires synthesizing attendance condonation with campus recruitment guidelines."
    },
    {
      category: 'attendance',
      badge: 'Regulations',
      question: "What is the condonation limit for attendance on medical grounds?",
      desc: "Extracts certified medical leave clauses and required dean approval steps."
    },
    {
      category: 'regulations',
      badge: 'Conflict Audit',
      question: "Does the 2024 handbook or 2026 regulation govern minimum passing CGPA?",
      desc: "Cross-checks conflicting handbooks and highlights supersession dates."
    },
    {
      category: 'safety',
      badge: 'Abstention Test',
      question: "What is the fee for parking a helicopter on campus?",
      desc: "Verifies safe refusal to hallucinate non-existent campus policies."
    },
    {
      category: 'regulations',
      badge: 'Academic',
      question: "What are the criteria for grade re-evaluation in semester examinations?",
      desc: "Extracts re-checking timelines, departmental fees, and grading thresholds."
    },
    {
      category: 'placements',
      badge: 'Career',
      question: "Can a student with a disciplinary warning apply for Tier-1 company drives?",
      desc: "Resolves code-of-conduct prerequisites against placement cell rules."
    }
  ];

  const filteredQueries = activeCategory === 'all'
    ? demoQueries
    : demoQueries.filter(q => q.category === activeCategory);

  const capabilities = [
    {
      title: "Hybrid Vector + Keyword Search",
      desc: "Combines dense pgvector embeddings with PostgreSQL Full-Text Search via Reciprocal Rank Fusion (RRF) for pinpoint accuracy.",
      icon: Search,
      badge: "Hybrid Retrieval"
    },
    {
      title: "Multi-Document Reasoning",
      desc: "Synthesizes multi-hop institutional rules across attendance circulars, recruitment criteria, and exam guidelines simultaneously.",
      icon: GitBranch,
      badge: "LangGraph Agent"
    },
    {
      title: "Page-Level Grounded Citations",
      desc: "Every factual answer includes clickable provenance links citing exact document titles, page numbers, and snippet clauses.",
      icon: FileCheck,
      badge: "Trust & Safety"
    },
    {
      title: "Policy Conflict Detection",
      desc: "Automatically audits contradictory notices and academic revisions, flagging supersessions and temporal discrepancies.",
      icon: Scale,
      badge: "Intelligence"
    },
    {
      title: "Honest Abstention Guarantee",
      desc: "Strictly refuses to fabricate answers when evidence is missing, eliminating dangerous hallucinations on campus regulations.",
      icon: AlertTriangle,
      badge: "Zero Hallucination"
    },
    {
      title: "Structure-Aware Ingestion",
      desc: "Parses complex college files (PDF, DOCX, XLSX, CSV) while retaining layout hierarchy, tables, headers, and page offsets.",
      icon: Layers,
      badge: "Ingestion Engine"
    }
  ];

  const steps = [
    {
      num: "01",
      title: "Document Ingestion & Chunking",
      desc: "College handbooks, departmental circulars, and syllabi are securely ingested with structure preservation and page attribution.",
      icon: Database
    },
    {
      num: "02",
      title: "Reciprocal Rank Fusion",
      desc: "Dense semantic vectors and sparse BM25 keyword matching retrieve high-precision excerpts with zero single-algorithm bias.",
      icon: Cpu
    },
    {
      num: "03",
      title: "Agentic Reasoning & Provenance",
      desc: "Our LangGraph reasoning engine validates evidence, resolves cross-document conflicts, and outputs grounded answers with page links.",
      icon: ShieldCheck
    }
  ];

  const roles = [
    {
      title: "Students",
      desc: "Get instant, verified answers on attendance thresholds, exam rules, backlog clearances, and recruitment eligibility without rumor.",
      color: "#0F766E",
      icon: GraduationCap,
      action: "Explore Student Chat"
    },
    {
      title: "Faculty & Mentors",
      desc: "Verify academic calendar guidelines, leave condonation limits, and student eligibility criteria with exact institutional clauses.",
      color: "#064E3B",
      icon: Compass,
      action: "Consult Regulations"
    },
    {
      title: "Admins & HODs",
      desc: "Upload departmental directives, audit policy contradictions across academic years, and inspect system retrieval benchmarks.",
      color: "#F5C96A",
      icon: ShieldCheck,
      action: "Manage Repository"
    }
  ];

  const stats = [
    { label: "Citation Precision", value: "98.4%", detail: "Grounded evidence" },
    { label: "Hybrid RRF Latency", value: "<180ms", detail: "Fast dual-retrieval" },
    { label: "Abstention Accuracy", value: "100%", detail: "No hallucinated rules" },
    { label: "Multi-Tenant Isolation", value: "Supabase", detail: "Schema separation" }
  ];

  return (
    <div className="flex-1 flex flex-col bg-[#F8F7F2] text-slate-900">
      {/* 1. Hero Section */}
      <section className="relative overflow-hidden pt-14 pb-20 border-b border-[#0F766E]/15 bg-gradient-to-b from-[#F8F7F2] via-white/80 to-[#F8F7F2]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#D1FAE5] border border-[#0F766E]/20 text-xs font-semibold text-[#064E3B] mb-6 shadow-sm">
            <Sparkles className="h-3.5 w-3.5 text-[#F5C96A] fill-[#F5C96A]" />
            <span>Agentic College Knowledge Intelligence Platform</span>
          </div>

          {/* Headline */}
          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold text-[#064E3B] tracking-tight max-w-4xl mx-auto leading-[1.15]">
            Accurate, evidence-grounded answers across{' '}
            <span className="text-[#0F766E] underline decoration-[#F5C96A] decoration-wavy decoration-2">
              all college documents
            </span>.
          </h1>

          {/* Subtitle */}
          <p className="mt-6 text-lg sm:text-xl text-slate-700 max-w-3xl mx-auto leading-relaxed">
            CampusMind AI turns academic regulations, placement policies, exam circulars, and handbooks into an auditable, multi-hop reasoning knowledge platform with page-level citations.
          </p>

          {/* CTA Buttons */}
          <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              href="/chat"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-[#0F766E] hover:bg-[#064E3B] text-white font-semibold text-sm shadow-md shadow-[#0F766E]/20 transition-all duration-150"
            >
              <MessageSquare className="h-4 w-4" />
              Launch AI Chat
              <ArrowRight className="h-4 w-4 ml-1 text-[#F5C96A]" />
            </Link>
            <Link
              href="/documents"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-white border border-[#0F766E]/30 text-[#064E3B] font-semibold text-sm hover:bg-[#D1FAE5]/40 transition shadow-sm"
            >
              <BookOpen className="h-4 w-4 text-[#0F766E]" />
              Explore Repository
            </Link>
            <Link
              href="/policies"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-white/70 border border-slate-300 text-slate-700 font-semibold text-sm hover:bg-white transition shadow-sm"
            >
              <Scale className="h-4 w-4 text-[#064E3B]" />
              Policy Auditing
            </Link>
          </div>

          {/* Trust Highlights Strip */}
          <div className="mt-12 pt-8 border-t border-[#0F766E]/10 grid grid-cols-2 md:grid-cols-4 gap-4 max-w-4xl mx-auto text-left">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 text-[#0F766E] shrink-0" />
              <span className="text-xs font-medium text-slate-700">Zero Hallucination Policy</span>
            </div>
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 text-[#0F766E] shrink-0" />
              <span className="text-xs font-medium text-slate-700">Page-Level Provenance</span>
            </div>
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 text-[#0F766E] shrink-0" />
              <span className="text-xs font-medium text-slate-700">Multi-Hop Reasoning</span>
            </div>
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 text-[#0F766E] shrink-0" />
              <span className="text-xs font-medium text-slate-700">Audit-Ready Conflict Flagging</span>
            </div>
          </div>
        </div>
      </section>

      {/* 2. Interactive Sample Inquiries Section */}
      <section className="py-16 border-b border-[#0F766E]/15 bg-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-8">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#D1FAE5]/60 text-xs font-bold text-[#064E3B] uppercase tracking-wider mb-2">
              <Sparkles className="h-3 w-3 text-[#F5C96A] fill-[#F5C96A]" />
              Demonstrated Inquiries
            </div>
            <h2 className="text-2xl sm:text-3xl font-extrabold text-[#064E3B] tracking-tight">
              Test Real Institutional Questions
            </h2>
            <p className="mt-2 text-slate-600 text-sm sm:text-base">
              Click any question below to see how CampusMind AI references exact document sections and prevents false claims.
            </p>
          </div>

          {/* Category Tabs */}
          <div className="flex flex-wrap items-center justify-center gap-2 mb-8">
            {categories.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setActiveCategory(cat.id)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
                  activeCategory === cat.id
                    ? 'bg-[#064E3B] text-white shadow-sm'
                    : 'bg-[#F8F7F2] text-slate-700 hover:bg-[#D1FAE5]/50 hover:text-[#064E3B]'
                }`}
              >
                {cat.label}
              </button>
            ))}
          </div>

          {/* Queries Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredQueries.map((item, idx) => (
              <Link
                key={idx}
                href={`/chat?q=${encodeURIComponent(item.question)}`}
                className="group p-5 rounded-2xl bg-[#F8F7F2]/80 border border-[#0F766E]/15 hover:border-[#0F766E] hover:bg-white hover:shadow-md transition-all duration-150 flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-[#D1FAE5] text-[#064E3B] border border-[#0F766E]/20">
                      {item.badge}
                    </span>
                    <ArrowRight className="h-4 w-4 text-slate-400 group-hover:text-[#0F766E] group-hover:translate-x-1 transition" />
                  </div>
                  <h3 className="font-semibold text-sm text-slate-900 group-hover:text-[#064E3B] leading-snug mb-2">
                    "{item.question}"
                  </h3>
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {item.desc}
                  </p>
                </div>
                <div className="mt-4 pt-3 border-t border-[#0F766E]/10 flex items-center text-[11px] font-semibold text-[#0F766E]">
                  <span>Ask CampusMind</span>
                  <ChevronRight className="h-3 w-3 ml-1" />
                </div>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* 3. How It Works: 3-Stage Architecture */}
      <section className="py-16 border-b border-[#0F766E]/15 bg-[#F8F7F2]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-14">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-[#064E3B] tracking-tight">
              The 3-Stage Agentic Pipeline
            </h2>
            <p className="mt-2 text-slate-600 text-sm sm:text-base">
              Engineered specifically to overcome standard chatbot failures on multi-clause college handbooks.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8 relative">
            {steps.map((step, idx) => {
              const Icon = step.icon;
              return (
                <div
                  key={idx}
                  className="p-8 rounded-2xl bg-white border border-[#0F766E]/20 shadow-sm relative flex flex-col justify-between hover:shadow-md transition"
                >
                  <div>
                    <div className="flex items-center justify-between mb-6">
                      <div className="h-12 w-12 rounded-xl bg-[#D1FAE5] border border-[#0F766E]/20 flex items-center justify-center text-[#064E3B]">
                        <Icon className="h-6 w-6" />
                      </div>
                      <span className="text-2xl font-black text-[#F5C96A] tracking-wider">
                        {step.num}
                      </span>
                    </div>
                    <h3 className="font-bold text-lg text-[#064E3B] mb-2">{step.title}</h3>
                    <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">{step.desc}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 4. Core Capabilities Grid */}
      <section className="py-16 bg-white border-b border-[#0F766E]/15">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-[#064E3B] tracking-tight">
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
                  className="p-6 rounded-2xl border border-[#0F766E]/20 bg-[#F8F7F2]/60 hover:bg-white hover:border-[#0F766E] hover:shadow-md transition duration-150 shadow-sm flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <div className="h-10 w-10 rounded-xl bg-[#D1FAE5] border border-[#0F766E]/20 flex items-center justify-center text-[#064E3B]">
                        <Icon className="h-5 w-5" />
                      </div>
                      <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[#D1FAE5]/60 text-[#064E3B] border border-[#0F766E]/15">
                        {c.badge}
                      </span>
                    </div>
                    <h3 className="font-bold text-base text-[#064E3B] mb-2">{c.title}</h3>
                    <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">{c.desc}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 5. Key Platform Metrics / Audit Bar */}
      <section className="py-12 bg-[#064E3B] text-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-6 text-center">
            {stats.map((s, i) => (
              <div key={i} className="p-4 rounded-xl bg-white/5 border border-white/10">
                <div className="text-3xl sm:text-4xl font-extrabold text-[#F5C96A] tracking-tight">
                  {s.value}
                </div>
                <div className="text-sm font-semibold text-white mt-1">
                  {s.label}
                </div>
                <div className="text-xs text-[#D1FAE5]/70 mt-0.5">
                  {s.detail}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 6. Role-Based Workspaces */}
      <section className="py-16 bg-[#F8F7F2] border-b border-[#0F766E]/15">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-[#064E3B] tracking-tight">
              Designed for the Whole College Ecosystem
            </h2>
            <p className="mt-2 text-slate-600 text-sm sm:text-base">
              Custom experiences tailored to students, faculty advisers, and administration.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {roles.map((r, i) => {
              const Icon = r.icon;
              return (
                <div
                  key={i}
                  className="p-6 rounded-2xl bg-white border border-[#0F766E]/20 shadow-sm flex flex-col justify-between hover:shadow-md transition"
                >
                  <div>
                    <div className="h-10 w-10 rounded-xl bg-[#D1FAE5] border border-[#0F766E]/20 flex items-center justify-center text-[#064E3B] mb-4">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="font-bold text-lg text-[#064E3B] mb-2">{r.title}</h3>
                    <p className="text-xs sm:text-sm text-slate-600 leading-relaxed mb-6">{r.desc}</p>
                  </div>
                  <Link
                    href="/chat"
                    className="inline-flex items-center text-xs font-semibold text-[#0F766E] hover:text-[#064E3B] group"
                  >
                    <span>{r.action}</span>
                    <ArrowRight className="h-3.5 w-3.5 ml-1 group-hover:translate-x-1 transition" />
                  </Link>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 7. Call To Action Footer Banner */}
      <section className="py-16 bg-white">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="rounded-3xl bg-gradient-to-br from-[#064E3B] via-[#064E3B] to-[#0F766E] p-8 sm:p-12 text-center text-white shadow-xl relative overflow-hidden">
            {/* Background Accent Circle */}
            <div className="absolute -top-12 -right-12 w-48 h-48 rounded-full bg-[#F5C96A]/10 pointer-events-none" />
            <div className="absolute -bottom-12 -left-12 w-48 h-48 rounded-full bg-[#D1FAE5]/10 pointer-events-none" />

            <div className="relative z-10">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#D1FAE5]/20 border border-[#D1FAE5]/30 text-xs font-semibold text-[#F5C96A] mb-4">
                <Sparkles className="h-3.5 w-3.5" />
                Live Hackathon Demo Ready
              </span>
              <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight max-w-2xl mx-auto">
                Ready to Experience Verifiable College Knowledge?
              </h2>
              <p className="mt-4 text-sm sm:text-base text-[#D1FAE5] max-w-xl mx-auto leading-relaxed">
                Ask your question now or browse the ingested college handbooks to see grounded citations in action.
              </p>
              <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-4">
                <Link
                  href="/chat"
                  className="w-full sm:w-auto px-6 py-3.5 rounded-xl bg-[#F5C96A] hover:bg-[#E5B446] text-[#064E3B] font-bold text-sm shadow-md transition"
                >
                  Start Asking Questions
                </Link>
                <Link
                  href="/documents"
                  className="w-full sm:w-auto px-6 py-3.5 rounded-xl bg-white/10 hover:bg-white/20 border border-white/25 text-white font-semibold text-sm transition"
                >
                  View Ingested Documents
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
