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
    <html lang="en">
      <head>
        <title>CampusMind AI — Agentic College Knowledge Intelligence</title>
        <meta name="description" content="Evidence-grounded multi-document college RAG platform" />
      </head>
      <body className="min-h-screen flex flex-col bg-[#F8F7F2] text-slate-900">
        <header className="sticky top-0 z-50 bg-[#F8F7F2]/95 backdrop-blur border-b border-[#0F766E]/15">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
            {/* Brand Logo */}
            <Link href="/" className="flex items-center gap-2.5 group">
              <div className="h-9 w-9 rounded-xl bg-[#064E3B] flex items-center justify-center text-[#F5C96A] shadow-sm shadow-[#064E3B]/20 group-hover:bg-[#0F766E] transition-colors">
                <GraduationCap className="h-5 w-5" />
              </div>
              <div>
                <span className="font-bold text-lg text-[#064E3B] tracking-tight flex items-center gap-1.5">
                  CampusMind <span className="text-xs px-1.5 py-0.5 rounded bg-[#D1FAE5] text-[#064E3B] font-semibold border border-[#0F766E]/20">AI</span>
                </span>
              </div>
            </Link>

            {/* Dropdown Menu Container */}
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                onClick={() => setIsMenuOpen((prev) => !prev)}
                aria-expanded={isMenuOpen}
                aria-label="Toggle navigation menu"
                className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white border border-[#0F766E]/25 text-[#064E3B] hover:bg-[#D1FAE5]/40 hover:border-[#0F766E] transition shadow-sm font-medium text-sm focus:outline-none"
              >
                <span className="h-2 w-2 rounded-full bg-[#0F766E] animate-pulse" />
                <span className="font-semibold text-xs text-[#064E3B]">Menu</span>
                {isMenuOpen ? (
                  <X className="h-4 w-4 text-[#064E3B]" />
                ) : (
                  <Menu className="h-4 w-4 text-[#064E3B]" />
                )}
              </button>

              {/* Dropdown Menu Popup */}
              {isMenuOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 rounded-2xl bg-white border border-[#0F766E]/20 shadow-2xl overflow-hidden z-50">
                  {/* Status & User Header */}
                  <div className="p-4 bg-[#F8F7F2] border-b border-[#0F766E]/15">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#D1FAE5] border border-[#0F766E]/25 text-[11px] font-semibold text-[#064E3B]">
                        <span className="h-2 w-2 rounded-full bg-[#0F766E] animate-pulse" />
                        Hybrid RAG Active
                      </div>
                      <span className="text-[11px] font-bold uppercase tracking-wider text-[#064E3B]/70">
                        v1.0.0
                      </span>
                    </div>

                    {isAuthenticated && userEmail && (
                      <div className="mt-2.5 flex items-center gap-2 text-xs text-slate-700">
                        <div className="h-6 w-6 rounded-full bg-[#0F766E] text-white flex items-center justify-center font-bold text-[10px]">
                          {userEmail[0].toUpperCase()}
                        </div>
                        <span className="truncate font-medium">{userEmail}</span>
                        <span className="ml-auto text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-[#D1FAE5] text-[#064E3B]">
                          {role.replace('_', ' ')}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Navigation Links */}
                  <div className="p-2">
                    <div className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-600">
                      Navigation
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
                                ? 'bg-[#D1FAE5] text-[#064E3B] font-semibold'
                                : 'text-slate-700 hover:bg-[#F8F7F2] hover:text-[#064E3B]'
                            }`}
                          >
                            <div className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                              isActive
                                ? 'bg-[#064E3B] text-[#F5C96A]'
                                : 'bg-[#D1FAE5] text-[#064E3B]'
                            }`}>
                              <Icon className="h-4 w-4" />
                            </div>
                            <div className="flex-1 min-w-0">
                              <div className="text-xs font-bold leading-tight">
                                {link.label}
                              </div>
                              <div className="text-[11px] text-slate-600 truncate mt-0.5">
                                {link.desc}
                              </div>
                            </div>
                            {isActive && (
                              <CheckCircle2 className="h-4 w-4 text-[#064E3B] shrink-0 mt-1" />
                            )}
                          </Link>
                        );
                      })}
                    </div>
                  </div>

                  {/* Role Selector Section */}
                  <div className="p-3 bg-[#F8F7F2]/80 border-t border-[#0F766E]/15">
                    <div className="flex items-center justify-between mb-2 px-1">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-600">
                        Demo Active Role
                      </span>
                      <span className="text-[10px] text-[#0F766E] font-medium">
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
                                ? 'bg-[#064E3B] text-white shadow-sm'
                                : 'bg-white border border-[#0F766E]/20 text-slate-700 hover:bg-[#D1FAE5]/40 hover:text-[#064E3B]'
                            }`}
                          >
                            <span>{r.label}</span>
                            {isCurrent && <span className="h-1.5 w-1.5 rounded-full bg-[#F5C96A]" />}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Auth Actions Footer */}
                  <div className="p-3 border-t border-[#0F766E]/15 bg-white flex items-center justify-between">
                    {isAuthenticated ? (
                      <button
                        type="button"
                        onClick={handleLogout}
                        className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-rose-200 text-xs font-semibold text-rose-700 bg-rose-50 hover:bg-rose-100 transition"
                      >
                        <LogOut className="h-3.5 w-3.5" />
                        <span>Sign Out</span>
                      </button>
                    ) : (
                      <Link
                        href="/auth"
                        onClick={() => setIsMenuOpen(false)}
                        className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-[#0F766E] hover:bg-[#064E3B] text-white text-xs font-semibold shadow-sm transition"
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
