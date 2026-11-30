'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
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
  LogOut
} from 'lucide-react';
import { api } from '@/lib/api';
import './globals.css';

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [role, setRole] = useState<'student' | 'faculty' | 'department_admin' | 'super_admin'>('student');
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [userEmail, setUserEmail] = useState<string | null>(null);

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
  };

  const navLinks = [
    { href: '/chat', label: 'AI Chat', icon: MessageSquare },
    { href: '/documents', label: 'Documents', icon: BookOpen },
    { href: '/policies', label: 'Policy Intelligence', icon: Scale },
    { href: '/evaluation', label: 'Evaluation Lab', icon: BarChart3 },
    { href: '/admin', label: 'Admin', icon: ShieldCheck },
  ];

  return (
    <html lang="en">
      <head>
        <title>CampusMind AI — Agentic College Knowledge Intelligence</title>
        <meta name="description" content="Evidence-grounded multi-document college RAG platform" />
      </head>
      <body className="min-h-screen flex flex-col bg-[#F8F7F2] text-slate-900">
        <header className="sticky top-0 z-50 bg-[#F8F7F2]/90 backdrop-blur border-b border-[#0F766E]/15">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
            <div className="flex items-center gap-6">
              <Link href="/" className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-xl bg-[#064E3B] flex items-center justify-center text-[#F5C96A] shadow-sm shadow-[#064E3B]/20">
                  <GraduationCap className="h-5 w-5" />
                </div>
                <div>
                  <span className="font-bold text-lg text-[#064E3B] tracking-tight flex items-center gap-1.5">
                    CampusMind <span className="text-xs px-1.5 py-0.5 rounded bg-[#D1FAE5] text-[#064E3B] font-semibold border border-[#0F766E]/20">AI</span>
                  </span>
                </div>
              </Link>

              <nav className="hidden md:flex items-center gap-1">
                {navLinks.map((link) => {
                  const Icon = link.icon;
                  const isActive = pathname === link.href;
                  return (
                    <Link
                      key={link.href}
                      href={link.href}
                      className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                        isActive
                          ? 'bg-[#D1FAE5] text-[#064E3B] font-semibold'
                          : 'text-slate-700 hover:text-[#064E3B] hover:bg-[#D1FAE5]/40'
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      {link.label}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="flex items-center gap-3">
              <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#D1FAE5] border border-[#0F766E]/25 text-xs font-semibold text-[#064E3B]">
                <span className="h-2 w-2 rounded-full bg-[#0F766E] animate-pulse" />
                Hybrid RAG Engine Active
              </div>

              {/* Role Switcher for Hackathon Demo */}
              <div className="flex items-center gap-2 border border-[#0F766E]/20 rounded-lg p-1 bg-white/80">
                <User className="h-3.5 w-3.5 text-[#0F766E] ml-1.5" />
                <select
                  value={role}
                  onChange={(e) => switchRole(e.target.value as any)}
                  className="bg-transparent text-xs font-medium text-slate-800 focus:outline-none pr-1"
                >
                  <option value="student">Role: Student</option>
                  <option value="faculty">Role: Faculty</option>
                  <option value="department_admin">Role: Dept Admin</option>
                  <option value="super_admin">Role: Super Admin</option>
                </select>
              </div>

              {isAuthenticated ? (
                <button
                  type="button"
                  onClick={handleLogout}
                  title={`Sign out (${userEmail || 'active user'})`}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:text-rose-600 hover:border-rose-300 bg-white hover:bg-rose-50 transition-colors"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Sign Out</span>
                </button>
              ) : (
                <Link
                  href="/auth"
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#0F766E] hover:bg-[#064E3B] text-xs font-medium text-white shadow-sm transition-colors"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  <span>Sign In</span>
                </Link>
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
