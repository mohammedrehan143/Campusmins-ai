'use client';

import React, { useState, useEffect, useRef } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  BookOpen,
  MessageSquare,
  ShieldCheck,
  Scale,
  BarChart3,
  Sparkles,
  User,
  GraduationCap,
  LogIn,
  LogOut,
  Menu,
  X,
  ChevronRight,
  CheckCircle2
} from 'lucide-react';
import { api } from '@/lib/api';
import './globals.css';

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [role, setRole] = useState<'student' | 'faculty' | 'department_admin' | 'super_admin'>('student');
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [isMenuOpen, setIsMenuOpen] = useState<boolean>(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const checkAuth = () => {
    if (typeof window !== 'undefined') {
      const token = localStorage.getItem('campusmind_token');
      const savedUser = localStorage.getItem('campusmind_user');
      setIsAuthenticated(!!token);
      if (savedUser) {
        try {
          const u = JSON.parse(savedUser);
          if (u.role) setRole(u.role);
          if (u.email) setUserEmail(u.email);
        } catch (e) {}
      } else {
        setUserEmail(null);
      }
    }
  };

  useEffect(() => {
    checkAuth();
    window.addEventListener('roleChanged', checkAuth);
    return () => window.removeEventListener('roleChanged', checkAuth);
  }, []);

  // Close menu on navigation
  useEffect(() => {
    setIsMenuOpen(false);
  }, [pathname]);

  // Close menu on outside click or ESC key
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setIsMenuOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsMenuOpen(false);
      }
    };

    if (isMenuOpen) {
      document.addEventListener('mousedown', handleOutsideClick);
      document.addEventListener('keydown', handleKeyDown);
    }
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isMenuOpen]);

  const switchRole = async (newRole: 'student' | 'faculty' | 'department_admin' | 'super_admin') => {
    setRole(newRole);
    try {
      await api.quickDemoLogin(newRole);
      checkAuth();
    } catch (e) {
      console.error('Failed to switch demo role:', e);
    }
  };

  const handleLogout = () => {
    api.logout();
    setIsAuthenticated(false);
    setUserEmail(null);
    setIsMenuOpen(false);
  };

  const restrictedForStudent = ['/documents', '/evaluation', '/admin'];
  useEffect(() => {
    if (role === 'student' && restrictedForStudent.some((prefix) => pathname?.startsWith(prefix))) {
      router.replace('/chat');
    }
  }, [role, pathname, router]);

  const allNavLinks = [
    { href: '/chat', label: 'AI Chat', desc: 'Query regulations & policies', icon: MessageSquare, hideForStudent: false },
    { href: '/documents', label: 'Documents', desc: 'Browse institutional circulars', icon: BookOpen, hideForStudent: true },
    { href: '/policies', label: 'Policy Intelligence', desc: 'Audit & detect conflicts', icon: Scale, hideForStudent: false },
    { href: '/evaluation', label: 'Evaluation Lab', desc: 'Benchmark retrieval & citations', icon: BarChart3, hideForStudent: true },
    { href: '/admin', label: 'Admin', desc: 'Manage access & system settings', icon: ShieldCheck, hideForStudent: true },
  ];
  const navLinks = role === 'student'
    ? allNavLinks.filter((link) => !link.hideForStudent)
    : allNavLinks;

  return (
    <html lang="en" className="dark">
      <head>
        <title>CampusMind AI — BMSIT&amp;M Intelligent Assistant</title>
        <meta name="description" content="Evidence-grounded institutional AI assistant for BMS Institute of Technology & Management" />
      </head>
      <body className="min-h-screen flex flex-col bg-[#0B1120] text-slate-100">
        <header className="sticky top-0 z-50 bg-[#0B1120]/90 backdrop-blur-md border-b border-slate-800/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
            {/* Brand Logo */}
            <Link href="/" className="flex items-center gap-2.5 group shrink-0">
              <div className="h-9 w-9 rounded-xl bg-sky-500/15 border border-sky-400/30 flex items-center justify-center text-sky-400 group-hover:bg-sky-500/25 transition-colors">
                <GraduationCap className="h-5 w-5" />
              </div>
              <div>
                <span className="font-bold text-base sm:text-lg text-slate-100 tracking-tight flex items-center gap-1.5">
                  CampusMind <span className="text-[11px] px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 font-semibold border border-indigo-400/30">BMSIT&amp;M</span>
                </span>
              </div>
            </Link>

            {/* Primary Desktop Navigation */}
            <nav className="hidden md:flex items-center gap-1">
              {navLinks.map((link) => {
                const Icon = link.icon;
                const isActive = pathname === link.href;
                return (
                  <Link
                    key={link.href}
                    href={link.href}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                      isActive
                        ? 'bg-slate-800 text-sky-300 border border-slate-700'
                        : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{link.label}</span>
                  </Link>
                );
              })}
            </nav>

            {/* Dropdown Menu Container */}
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                onClick={() => setIsMenuOpen((prev) => !prev)}
                aria-expanded={isMenuOpen}
                aria-label="Toggle navigation menu"
                className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700/80 text-slate-200 hover:bg-slate-800 hover:border-slate-600 transition font-medium text-sm focus:outline-none"
              >
                <span className="h-2 w-2 rounded-full bg-emerald-400" />
                <span className="font-semibold text-xs text-slate-200 capitalize">{role.replace('_', ' ')}</span>
                {isMenuOpen ? (
                  <X className="h-4 w-4 text-slate-400" />
                ) : (
                  <Menu className="h-4 w-4 text-slate-400" />
                )}
              </button>

              {/* Dropdown Menu Popup */}
              {isMenuOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 rounded-2xl bg-[#111827] border border-slate-700/80 shadow-2xl overflow-hidden z-50">
                  {/* Status & User Header */}
                  <div className="p-4 bg-slate-900/80 border-b border-slate-800">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/25 text-[11px] font-semibold text-emerald-300">
                        <span className="h-2 w-2 rounded-full bg-emerald-400" />
                        Hybrid RAG Active
                      </div>
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        BMSIT&amp;M
                      </span>
                    </div>

                    {isAuthenticated && userEmail && (
                      <div className="mt-2.5 flex items-center gap-2 text-xs text-slate-300">
                        <div className="h-6 w-6 rounded-full bg-indigo-600 text-white flex items-center justify-center font-bold text-[10px]">
                          {userEmail[0].toUpperCase()}
                        </div>
                        <span className="truncate font-medium">{userEmail}</span>
                        <span className="ml-auto text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 border border-sky-500/25">
                          {role.replace('_', ' ')}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Navigation Links */}
                  <div className="p-2">
                    <div className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                      Workspace
                    </div>
                    <div className="space-y-1">
                      {navLinks.map((link) => {
                        const Icon = link.icon;
                        const isActive = pathname === link.href;
                        return (
                          <Link
                            key={link.href}
                            href={link.href}
                            onClick={() => setIsMenuOpen(false)}
                            className={`flex items-start gap-3 p-2.5 rounded-xl transition ${
                              isActive
                                ? 'bg-slate-800 text-sky-300 font-semibold'
                                : 'text-slate-300 hover:bg-slate-800/60 hover:text-white'
                            }`}
                          >
                            <div className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                              isActive
                                ? 'bg-sky-500/20 text-sky-300 border border-sky-500/30'
                                : 'bg-slate-800 text-slate-300'
                            }`}>
                              <Icon className="h-4 w-4" />
                            </div>
                            <div className="flex-1 min-w-0">
                              <div className="text-xs font-bold leading-tight">
                                {link.label}
                              </div>
                              <div className="text-[11px] text-slate-400 truncate mt-0.5">
                                {link.desc}
                              </div>
                            </div>
                            {isActive && (
                              <CheckCircle2 className="h-4 w-4 text-sky-400 shrink-0 mt-1" />
                            )}
                          </Link>
                        );
                      })}
                    </div>
                  </div>

                  {/* Role Selector Section */}
                  <div className="p-3 bg-slate-900/60 border-t border-slate-800">
                    <div className="flex items-center justify-between mb-2 px-1">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Demo Active Role
                      </span>
                      <span className="text-[10px] text-sky-400 font-medium">
                        RBAC Simulation
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-1.5">
                      {[
                        { id: 'student', label: 'Student' },
                        { id: 'faculty', label: 'Faculty' },
                        { id: 'department_admin', label: 'Dept Admin' },
                        { id: 'super_admin', label: 'Super Admin' },
                      ].map((r) => {
                        const isCurrent = role === r.id;
                        return (
                          <button
                            key={r.id}
                            type="button"
                            onClick={() => switchRole(r.id as any)}
                            className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold text-left transition flex items-center justify-between ${
                              isCurrent
                                ? 'bg-sky-600 text-white shadow-sm'
                                : 'bg-slate-800 border border-slate-700 text-slate-300 hover:bg-slate-700 hover:text-white'
                            }`}
                          >
                            <span>{r.label}</span>
                            {isCurrent && <span className="h-1.5 w-1.5 rounded-full bg-white" />}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Auth Actions Footer */}
                  <div className="p-3 border-t border-slate-800 bg-[#111827] flex items-center justify-between">
                    {isAuthenticated ? (
                      <button
                        type="button"
                        onClick={handleLogout}
                        className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-rose-500/30 text-xs font-semibold text-rose-300 bg-rose-500/10 hover:bg-rose-500/20 transition"
                      >
                        <LogOut className="h-3.5 w-3.5" />
                        <span>Sign Out</span>
                      </button>
                    ) : (
                      <Link
                        href="/auth"
                        onClick={() => setIsMenuOpen(false)}
                        className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold shadow-sm transition"
                      >
                        <LogIn className="h-3.5 w-3.5" />
                        <span>Sign In to CampusMind</span>
                      </Link>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 flex flex-col">
          {children}
        </main>
      </body>
    </html>
  );
}
