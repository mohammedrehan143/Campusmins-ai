'use client';

import React, { useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  GraduationCap,
  User,
  Mail,
  Lock,
  ArrowRight,
  CheckCircle,
  AlertCircle,
} from 'lucide-react';
import { api } from '@/lib/api';

export default function AuthPage() {
  const router = useRouter();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState<'student' | 'faculty' | 'department_admin' | 'super_admin'>('student');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setIsLoading(true);

    try {
      if (mode === 'login') {
        await api.login({ email, password });
        setSuccess('Signed in. Redirecting to chat...');
      } else {
        await api.register({ email, password, full_name: fullName, role });
        setSuccess('Account created. Redirecting to chat...');
      }

      window.dispatchEvent(new Event('roleChanged'));
      setTimeout(() => {
        router.push('/chat');
      }, 700);
    } catch (err: any) {
      setError(err.message || 'Sign-in failed. Please check your credentials.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleQuickDemo = async (demoRole: 'student' | 'faculty' | 'department_admin' | 'super_admin') => {
    setError(null);
    setIsLoading(true);
    try {
      await api.quickDemoLogin(demoRole);
      setSuccess(`Signed in as ${demoRole.replace('_', ' ')}. Redirecting...`);
      window.dispatchEvent(new Event('roleChanged'));
      setTimeout(() => {
        router.push('/chat');
      }, 600);
    } catch (err: any) {
      setError(err.message || 'Quick sign-in failed.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-[85vh] flex items-center justify-center py-12 px-4 sm:px-6 lg:px-8 bg-[#0B1120]">
      <div className="max-w-md w-full space-y-6 bg-[#111827] p-8 rounded-sm border border-slate-800">
        <div className="text-center">
          <div className="mx-auto h-11 w-11 rounded-sm bg-sky-500/15 border border-sky-500/30 flex items-center justify-center text-sky-400">
            <GraduationCap className="h-6 w-6" />
          </div>
          <h2 className="mt-4 text-xl font-bold text-white tracking-tight">
            {mode === 'login' ? 'Sign in to CampusMind' : 'Create your CampusMind account'}
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Access BMSIT&amp;M circulars, regulations, and policy tools
          </p>
        </div>

        {/* Tab switch */}
        <div className="flex rounded-sm bg-[#0B1120] p-1 border border-slate-800">
          <button
            type="button"
            onClick={() => { setMode('login'); setError(null); }}
            className={`flex-1 py-2 text-xs font-semibold rounded-sm transition-colors ${
              mode === 'login' ? 'bg-slate-800 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => { setMode('register'); setError(null); }}
            className={`flex-1 py-2 text-xs font-semibold rounded-sm transition-colors ${
              mode === 'register' ? 'bg-slate-800 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Register
          </button>
        </div>

        {error && (
          <div className="p-3 rounded-sm bg-rose-500/10 border border-rose-500/30 flex items-start gap-2.5 text-rose-300 text-xs">
            <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
            <div>{error}</div>
          </div>
        )}

        {success && (
          <div className="p-3 rounded-sm bg-emerald-500/10 border border-emerald-500/30 flex items-start gap-2.5 text-emerald-300 text-xs">
            <CheckCircle className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
            <div>{success}</div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'register' && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Full Name</label>
              <div className="relative">
                <User className="h-4 w-4 text-slate-500 absolute left-3 top-2.5" />
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Ananya Rao"
                  className="w-full pl-9 pr-3 py-2 text-sm bg-[#0B1120] text-slate-100 placeholder-slate-500 border border-slate-700 rounded-sm focus:ring-1 focus:ring-sky-500 focus:border-sky-500 focus:outline-none"
                />
              </div>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">College Email</label>
            <div className="relative">
              <Mail className="h-4 w-4 text-slate-500 absolute left-3 top-2.5" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@bmsit.in"
                className="w-full pl-9 pr-3 py-2 text-sm bg-[#0B1120] text-slate-100 placeholder-slate-500 border border-slate-700 rounded-sm focus:ring-1 focus:ring-sky-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Password</label>
            <div className="relative">
              <Lock className="h-4 w-4 text-slate-500 absolute left-3 top-2.5" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full pl-9 pr-3 py-2 text-sm bg-[#0B1120] text-slate-100 placeholder-slate-500 border border-slate-700 rounded-sm focus:ring-1 focus:ring-sky-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          {mode === 'register' && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Role</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as any)}
                className="w-full px-3 py-2 text-sm bg-[#0B1120] text-slate-100 border border-slate-700 rounded-sm focus:ring-1 focus:ring-sky-500 focus:border-sky-500 focus:outline-none"
              >
                <option value="student">Student</option>
                <option value="faculty">Faculty</option>
                <option value="department_admin">Department Admin</option>
                <option value="super_admin">Super Admin</option>
              </select>
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="w-full py-2.5 px-4 rounded-sm bg-sky-600 hover:bg-sky-500 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-50"
          >
            {isLoading ? (
              <span className="inline-block h-4 w-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
            ) : (
              <>
                {mode === 'login' ? 'Sign In' : 'Create Account'}
                <ArrowRight className="h-4 w-4" />
              </>
            )}
          </button>
        </form>

        {/* Quick Demo Access */}
        <div className="pt-4 border-t border-slate-800">
          <div className="text-xs font-semibold text-slate-400 mb-2">
            Quick Demo Access
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => handleQuickDemo('student')}
              className="px-2.5 py-1.5 rounded-sm border border-slate-800 bg-[#0B1120] hover:bg-slate-800 text-xs font-medium text-slate-300 text-left transition-colors"
            >
              Student
            </button>
            <button
              type="button"
              onClick={() => handleQuickDemo('faculty')}
              className="px-2.5 py-1.5 rounded-sm border border-slate-800 bg-[#0B1120] hover:bg-slate-800 text-xs font-medium text-slate-300 text-left transition-colors"
            >
              Faculty
            </button>
            <button
              type="button"
              onClick={() => handleQuickDemo('department_admin')}
              className="px-2.5 py-1.5 rounded-sm border border-slate-800 bg-[#0B1120] hover:bg-slate-800 text-xs font-medium text-slate-300 text-left transition-colors"
            >
              Dept Admin
            </button>
            <button
              type="button"
              onClick={() => handleQuickDemo('super_admin')}
              className="px-2.5 py-1.5 rounded-sm border border-slate-800 bg-[#0B1120] hover:bg-slate-800 text-xs font-medium text-slate-300 text-left transition-colors"
            >
              Super Admin
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
