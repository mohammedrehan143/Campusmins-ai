'use client';

import React, { useState, useEffect, useRef, Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import {
  Send,
  Plus,
  Trash2,
  BookOpen,
  FileText,
  CheckCircle,
  AlertTriangle,
  HelpCircle,
  ChevronRight,
  Clock,
  Sparkles,
  Star,
  X,
  ExternalLink,
  Info
} from 'lucide-react';
import { api } from '@/lib/api';
import { ChatMessage, Conversation, CitationItem } from '@/types';

function ChatContent() {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get('q');

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputMessage, setInputMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [selectedCitation, setSelectedCitation] = useState<CitationItem | null>(null);
  const [expandedReasoning, setExpandedReasoning] = useState<Record<string, boolean>>({});
  const [userRole, setUserRole] = useState<'student' | 'faculty' | 'department_admin' | 'super_admin'>('student');
  const isAdminMode = userRole === 'department_admin' || userRole === 'super_admin';

  // Feedback state
  const [feedbackMsgId, setFeedbackMsgId] = useState<string | null>(null);
  const [feedbackRating, setFeedbackRating] = useState<number>(5);
  const [feedbackComment, setFeedbackComment] = useState('');
  const [feedbackSuccess, setFeedbackSuccess] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const syncUserRole = () => {
      if (typeof window === 'undefined') return;
      try {
        const saved = localStorage.getItem('campusmind_user');
        if (saved) {
          const parsed = JSON.parse(saved);
          if (parsed?.role) {
            setUserRole(parsed.role);
            return;
          }
        }
      } catch (e) {}
      setUserRole('student');
    };

    syncUserRole();
    window.addEventListener('roleChanged', syncUserRole);
    window.addEventListener('storage', syncUserRole);
    return () => {
      window.removeEventListener('roleChanged', syncUserRole);
      window.removeEventListener('storage', syncUserRole);
    };
  }, []);

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    if (initialQuery && messages.length === 0) {
      handleSendMessage(initialQuery);
    }
  }, [initialQuery]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const loadConversations = async () => {
    try {
      if (typeof window !== 'undefined' && !localStorage.getItem('campusmind_token')) {
        await api.quickDemoLogin('student');
        window.dispatchEvent(new Event('roleChanged'));
      }
      const data = await api.listConversations();
      setConversations(data);
      if (data.length > 0 && !activeConvId) {
        selectConversation(data[0].id);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const selectConversation = async (convId: string) => {
    setActiveConvId(convId);
    try {
      const msgs = await api.getConversationMessages(convId);
      setMessages(msgs);
    } catch (e) {
      console.error(e);
    }
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setInputMessage('');
  };

  const handleDeleteConversation = async (e: React.MouseEvent, convId: string) => {
    e.stopPropagation();
    try {
      await api.deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        startNewChat();
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleSendMessage = async (textToSend?: string) => {
    const text = textToSend || inputMessage;
    if (!text.trim() || isLoading) return;

    const userMsg: ChatMessage = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConvId || 'temp',
      role: 'user',
      content: text,
      answer_status: 'grounded',
      created_at: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputMessage('');
    setIsLoading(true);

    try {
      if (typeof window !== 'undefined' && !localStorage.getItem('campusmind_token')) {
        await api.quickDemoLogin('student');
        window.dispatchEvent(new Event('roleChanged'));
      }

      const response = await api.sendChatMessage({
        message: text,
        conversation_id: activeConvId || undefined,
      });

      if (!activeConvId) {
        setActiveConvId(response.conversation_id);
        loadConversations();
      }

      const assistantMsg: ChatMessage = {
        id: response.message_id,
        conversation_id: response.conversation_id,
        role: 'assistant',
        content: response.answer,
        answer_status: response.answer_status,
        citations: response.citations,
        reasoning_steps: response.reasoning_steps,
        latency_ms: response.latency_ms,
        created_at: response.created_at || new Date().toISOString(),
      };

      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err: any) {
      const errorMsg: ChatMessage = {
        id: `err-${Date.now()}`,
        conversation_id: activeConvId || 'err',
        role: 'assistant',
        content: `Error: ${err.message || 'Unable to connect to knowledge intelligence service.'}`,
        answer_status: 'unsupported',
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  const toggleReasoning = (msgId: string) => {
    setExpandedReasoning((prev) => ({
      ...prev,
      [msgId]: !prev[msgId],
    }));
  };

  const handleFeedbackSubmit = async () => {
    if (!feedbackMsgId) return;
    try {
      await api.submitFeedback({
        message_id: feedbackMsgId,
        rating: feedbackRating,
        comment: feedbackComment,
      });
      setFeedbackSuccess(true);
      setTimeout(() => {
        setFeedbackMsgId(null);
        setFeedbackSuccess(false);
        setFeedbackComment('');
      }, 1500);
    } catch (e) {
      console.error(e);
    }
  };

  const formatAssistantContent = (content: string) => {
    if (isAdminMode) return content;
    return content.replace(/\n*\*\*Sources & Citations:\*\*[\s\S]*$/i, '').trim();
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'grounded':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle className="h-3 w-3" />
            Verified & Grounded
          </span>
        );
      case 'conflicting':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-50 text-amber-700 border border-amber-200">
            <AlertTriangle className="h-3 w-3" />
            Policy Conflict Flagged
          </span>
        );
      case 'unsupported':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700 border border-slate-300">
            <HelpCircle className="h-3 w-3" />
            Honest Abstention (Insufficient Evidence)
          </span>
        );
      default:
        return null;
    }
  };

  return (
    <div className="flex-1 flex overflow-hidden h-[calc(100vh-4rem)] bg-[#0B1120] text-slate-100">
      {/* Conversations Sidebar */}
      <aside className="hidden md:flex w-72 border-r border-slate-800 bg-[#0F172A] flex-col shrink-0">
        <div className="p-3 border-b border-slate-800">
          <button
            onClick={startNewChat}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-sky-600 text-white font-semibold text-xs hover:bg-sky-500 transition shadow-sm"
          >
            <Plus className="h-4 w-4" />
            New Conversation
          </button>
        </div>

        <div className="flex-1 overflow-y-auto custom-scrollbar p-2 space-y-1">
          <div className="px-2 py-1 text-[11px] font-semibold uppercase text-slate-500 tracking-wider">
            Recent Conversations
          </div>
          {conversations.length === 0 ? (
            <div className="p-4 text-xs text-slate-500 text-center">No previous conversations</div>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => selectConversation(c.id)}
                className={`group flex items-center justify-between p-2.5 rounded-lg text-xs cursor-pointer transition ${
                  activeConvId === c.id
                    ? 'bg-slate-800 text-sky-300 font-medium border border-slate-700'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
                }`}
              >
                <div className="flex items-center gap-2 truncate">
                  <FileText className="h-3.5 w-3.5 text-slate-500 shrink-0" />
                  <span className="truncate">{c.title}</span>
                </div>
                <button
                  onClick={(e) => handleDeleteConversation(e, c.id)}
                  className="opacity-0 group-hover:opacity-100 p-1 text-slate-500 hover:text-rose-400 rounded transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Main Chat Interface */}
      <div className="flex-1 flex flex-col h-full overflow-hidden bg-[#0B1120] relative">
        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto custom-scrollbar p-4 sm:p-6 space-y-6">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto p-6">
              <div className="h-12 w-12 rounded-2xl bg-sky-500/15 border border-sky-500/30 text-sky-400 flex items-center justify-center mb-4">
                <Sparkles className="h-6 w-6" />
              </div>
              <h2 className="text-lg font-bold text-white">Ask CampusMind AI</h2>
              <p className="mt-1.5 text-xs text-slate-400 leading-relaxed">
                Ask about BMSIT&amp;M attendance, CIE/SEE exams, placements, NSS/NCMC, or circulars. Click any citation card to inspect exact PDF provenance.
              </p>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-3xl rounded-2xl p-4 sm:p-5 shadow-sm ${
                    m.role === 'user'
                      ? 'bg-sky-600 text-white rounded-br-none'
                      : 'bg-[#111827] border border-slate-800 text-slate-200 rounded-bl-none'
                  }`}
                >
                  {/* Status header for assistant (Admin view only) */}
                  {m.role === 'assistant' && isAdminMode && (
                    <div className="flex items-center justify-between border-b border-slate-100 pb-2 mb-3">
                      <div className="flex items-center gap-2">
                        {getStatusBadge(m.answer_status)}
                        {m.latency_ms ? (
                          <span className="flex items-center gap-1 text-[11px] text-slate-400">
                            <Clock className="h-3 w-3" />
                            {m.latency_ms} ms
                          </span>
                        ) : null}
                      </div>

                      <button
                        onClick={() => setFeedbackMsgId(m.id)}
                        className="text-[11px] text-slate-400 hover:text-indigo-600 transition flex items-center gap-1"
                      >
                        <Star className="h-3 w-3" />
                        Rate
                      </button>
                    </div>
                  )}

                  {/* Body Text */}
                  <div className="text-xs sm:text-sm whitespace-pre-wrap leading-relaxed">
                    {m.role === 'assistant' ? formatAssistantContent(m.content) : m.content}
                  </div>

                  {/* Reasoning Steps Accordion (Admin view only) */}
                  {m.role === 'assistant' && isAdminMode && m.reasoning_steps && m.reasoning_steps.length > 0 && (
                    <div className="mt-4 border-t border-slate-100 pt-2">
                      <button
                        onClick={() => toggleReasoning(m.id)}
                        className="text-[11px] font-semibold text-slate-500 hover:text-indigo-600 flex items-center gap-1 transition"
                      >
                        <ChevronRight
                          className={`h-3.5 w-3.5 transition-transform ${
                            expandedReasoning[m.id] ? 'rotate-90' : ''
                          }`}
                        />
                        Agent Reasoning Trace ({m.reasoning_steps.length} steps)
                      </button>

                      {expandedReasoning[m.id] && (
                        <div className="mt-2 p-2.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5 text-[11px] text-slate-600 font-mono">
                          {m.reasoning_steps.map((step, idx) => (
                            <div key={idx} className="flex items-start gap-1.5">
                              <span className="text-indigo-500 shrink-0">[{idx + 1}]</span>
                              <span>{step}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Evidence Explorer Citation Cards (Visible to all users) */}
                  {m.role === 'assistant' && m.citations && m.citations.length > 0 && (
                    <div className="mt-4 border-t border-slate-800 pt-3">
                      <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-2 flex items-center gap-1.5">
                        <BookOpen className="h-3.5 w-3.5 text-sky-400" />
                        Evidence Explorer ({m.citations.length} source{m.citations.length > 1 ? 's' : ''})
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {m.citations.map((c, i) => (
                          <button
                            type="button"
                            key={i}
                            onClick={() => setSelectedCitation(c)}
                            className="text-left p-2.5 rounded-xl border border-slate-800 bg-slate-900/70 hover:bg-slate-800 hover:border-sky-500/50 transition cursor-pointer flex flex-col justify-between"
                          >
                            <div>
                              <div className="font-semibold text-xs text-slate-100 truncate">
                                {c.document_title}
                              </div>
                              {c.filename && (
                                <div className="text-[10px] text-slate-500 truncate">
                                  {c.filename}
                                </div>
                              )}
                              <div className="text-[11px] text-sky-400 font-medium mt-0.5">
                                Page {c.page_number} • {c.section_title || 'General'}
                              </div>
                              <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">
                                &ldquo;{c.snippet}&rdquo;
                              </p>
                            </div>
                            <div className="text-[10px] text-slate-500 mt-2 flex items-center justify-between">
                              <span>{c.academic_year || 'Institutional Record'}</span>
                              <span className="text-sky-400 font-medium flex items-center gap-0.5">
                                Inspect <ExternalLink className="h-2.5 w-2.5" />
                              </span>
                            </div>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {isLoading && (
            <div className="flex items-start">
              <div className="max-w-md rounded-2xl p-4 bg-[#111827] border border-slate-800 shadow-sm flex items-center gap-3">
                <div className="h-4 w-4 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
                <span className="text-xs text-slate-300 font-medium">
                  Retrieving evidence &amp; verifying claims...
                </span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input Bar */}
        <div className="p-3 sm:p-4 bg-[#0F172A] border-t border-slate-800">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSendMessage();
            }}
            className="flex items-center gap-2 max-w-4xl mx-auto"
          >
            <input
              type="text"
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              placeholder="Ask an academic, attendance, placement, or examination question..."
              className="flex-1 px-4 py-2.5 rounded-xl border border-slate-700 text-xs sm:text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent transition bg-[#111827]"
            />
            <button
              type="submit"
              disabled={!inputMessage.trim() || isLoading}
              className="p-2.5 sm:px-4 sm:py-2.5 rounded-xl bg-sky-600 text-white font-semibold text-xs hover:bg-sky-500 disabled:opacity-50 transition shadow-sm flex items-center gap-1.5"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </div>
      </div>

      {/* Evidence Explorer Drawer (Accessible to all users) */}
      {selectedCitation && (
        <div className="fixed inset-y-0 right-0 w-full sm:w-96 bg-[#111827] text-slate-100 shadow-2xl border-l border-slate-800 z-50 flex flex-col p-6">
          <div className="flex items-center justify-between border-b border-slate-800 pb-4 mb-4">
            <div className="flex items-center gap-2 text-sky-400 font-semibold text-sm">
              <BookOpen className="h-4 w-4" />
              Evidence Explorer
            </div>
            <button
              onClick={() => setSelectedCitation(null)}
              className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="space-y-4 flex-1 overflow-y-auto custom-scrollbar">
            <div>
              <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                Document Title
              </span>
              <h3 className="font-bold text-white text-sm mt-0.5">
                {selectedCitation.document_title}
              </h3>
              {selectedCitation.filename && (
                <p className="text-xs text-slate-400 mt-0.5 break-all">
                  File: <span className="font-mono text-slate-300">{selectedCitation.filename}</span>
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800">
                <span className="text-slate-500 text-[10px] block">PAGE NUMBER</span>
                <span className="font-bold text-sky-300">
                  Page {selectedCitation.page_number}
                </span>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800">
                <span className="text-slate-500 text-[10px] block">RELEVANCE</span>
                <span className="font-bold text-emerald-400">
                  {(selectedCitation.relevance_score * 100).toFixed(0)}% Match
                </span>
              </div>
            </div>

            {(selectedCitation.academic_year || selectedCitation.version) && (
              <div className="flex items-center gap-2 text-[11px] text-slate-400">
                {selectedCitation.academic_year && (
                  <span className="px-2 py-0.5 rounded bg-slate-900 border border-slate-800">
                    Year: {selectedCitation.academic_year}
                  </span>
                )}
                {selectedCitation.version && (
                  <span className="px-2 py-0.5 rounded bg-slate-900 border border-slate-800">
                    Version: v{selectedCitation.version}
                  </span>
                )}
              </div>
            )}

            <div>
              <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                Section Heading
              </span>
              <div className="text-xs font-semibold text-slate-200 mt-1">
                {selectedCitation.section_title || 'General Clause'}
              </div>
            </div>

            <div>
              <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                Extracted Passage
              </span>
              <div className="mt-1 p-3 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 leading-relaxed font-mono">
                {selectedCitation.snippet}
              </div>
            </div>

            {selectedCitation.source_url && (
              <a
                href={selectedCitation.source_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between p-3 rounded-xl bg-sky-500/10 border border-sky-500/30 text-xs font-semibold text-sky-300 hover:bg-sky-500/20 transition"
              >
                <span>Open Original Source URL</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}

            <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 text-[11px] text-slate-400 flex items-start gap-2">
              <Info className="h-4 w-4 shrink-0 text-sky-400 mt-0.5" />
              <span>
                This passage was retrieved from official BMSIT&amp;M records and verified against the answer.
              </span>
            </div>
          </div>
        </div>
      )}

      {/* User Feedback Dialog Modal */}
      {feedbackMsgId && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-sm w-full p-6 shadow-xl border border-slate-100">
            <h3 className="font-bold text-slate-900 text-sm">Rate Answer Quality</h3>
            <p className="text-xs text-slate-500 mt-1">
              Your evaluation helps benchmark answer faithfulness and citation accuracy.
            </p>

            {feedbackSuccess ? (
              <div className="mt-4 p-3 rounded-xl bg-emerald-50 text-emerald-700 text-xs text-center font-medium">
                Thank you! Feedback recorded.
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                <div className="flex items-center justify-center gap-2">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <button
                      key={star}
                      onClick={() => setFeedbackRating(star)}
                      className={`p-1.5 transition ${
                        feedbackRating >= star ? 'text-amber-400' : 'text-slate-200'
                      }`}
                    >
                      <Star className="h-6 w-6 fill-current" />
                    </button>
                  ))}
                </div>

                <textarea
                  value={feedbackComment}
                  onChange={(e) => setFeedbackComment(e.target.value)}
                  placeholder="Optional comments regarding citation accuracy or completeness..."
                  className="w-full p-2.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  rows={3}
                />

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    onClick={() => setFeedbackMsgId(null)}
                    className="px-3 py-1.5 rounded-lg text-xs text-slate-600 hover:bg-slate-100 font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleFeedbackSubmit}
                    className="px-3 py-1.5 rounded-lg text-xs bg-indigo-600 text-white font-medium hover:bg-indigo-700"
                  >
                    Submit Feedback
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function ChatPage() {
  return (
    <Suspense fallback={<div className="p-12 text-center text-xs text-slate-400">Initializing Knowledge Assistant...</div>}>
      <ChatContent />
    </Suspense>
  );
}
