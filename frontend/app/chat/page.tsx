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
import { DEMO_QUESTION_CATEGORIES } from '@/lib/demoQuestions';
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
  const [expandedEvidence, setExpandedEvidence] = useState<Record<string, boolean>>({});
  const [activeDemoCat, setActiveDemoCat] = useState<string>(DEMO_QUESTION_CATEGORIES[0].id);
  const [showTryAsking, setShowTryAsking] = useState<boolean>(false);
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

  const toggleEvidence = (msgId: string) => {
    setExpandedEvidence((prev) => ({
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

  const renderMarkdownInline = (text: string) => {
    const parts = text.split(/(\*\*[^*]+\*\*)/g);
    return parts.map((part, i) => {
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
        return (
          <strong key={i} className="font-semibold text-[#F5F5F5]">
            {part.slice(2, -2)}
          </strong>
        );
      }
      return <React.Fragment key={i}>{part}</React.Fragment>;
    });
  };

  const renderAssistantMarkdown = (content: string) => {
    const cleaned = formatAssistantContent(content);
    const lines = cleaned.split('\n');
    const blocks: React.ReactNode[] = [];
    let bulletBuffer: string[] = [];

    const flushBullets = (keyPrefix: string) => {
      if (bulletBuffer.length === 0) return;
      blocks.push(
        <ul key={`${keyPrefix}-ul`} className="list-disc pl-5 space-y-1.5 my-2 text-[#F5F5F5]">
          {bulletBuffer.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderMarkdownInline(item)}
            </li>
          ))}
        </ul>
      );
      bulletBuffer = [];
    };

    lines.forEach((rawLine, idx) => {
      const line = rawLine.trim();
      if (!line) {
        flushBullets(`empty-${idx}`);
        return;
      }
      if (/^[-*•]\s+/.test(line)) {
        bulletBuffer.push(line.replace(/^[-*•]\s+/, ''));
        return;
      }
      flushBullets(`line-${idx}`);
      if (/^(?:Source|Sources):/i.test(line)) {
        blocks.push(
          <div key={`src-${idx}`} className="mt-2.5 text-[11px] text-[#FFD700] font-medium">
            {renderMarkdownInline(line)}
          </div>
        );
        return;
      }
      blocks.push(
        <p key={`p-${idx}`} className="leading-relaxed my-1.5">
          {renderMarkdownInline(line)}
        </p>
      );
    });
    flushBullets('end');
    return blocks;
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'grounded':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
            <CheckCircle className="h-3 w-3" />
            Verified & Grounded
          </span>
        );
      case 'conflicting':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-[#FFD700]/15 text-[#FFD700] border border-[#FFD700]/30">
            <AlertTriangle className="h-3 w-3" />
            Policy Conflict Flagged
          </span>
        );
      case 'unsupported':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-[#191919] text-[#B8B8B8] border border-[#303030]">
            <HelpCircle className="h-3 w-3" />
            Honest Abstention (Insufficient Evidence)
          </span>
        );
      default:
        return null;
    }
  };

  return (
    <div className="flex-1 flex overflow-hidden h-[calc(100vh-4rem)] bg-[#000000] text-[#F5F5F5]">
      {/* Conversations Sidebar */}
      <aside className="hidden md:flex w-72 border-r border-[#303030] bg-[#0B0B0B] flex-col shrink-0">
        <div className="p-3 border-b border-[#303030]">
          <button
            onClick={startNewChat}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-sm bg-[#FFD700] text-[#000000] font-semibold text-xs hover:bg-[#FFE44D] transition"
          >
            <Plus className="h-4 w-4" />
            New Conversation
          </button>
        </div>

        <div className="flex-1 overflow-y-auto custom-scrollbar p-2 space-y-1">
          <div className="px-2 py-1 text-[11px] font-semibold uppercase text-[#858585] tracking-wider">
            Recent Conversations
          </div>
          {conversations.length === 0 ? (
            <div className="p-4 text-xs text-[#858585] text-center">No previous conversations</div>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => selectConversation(c.id)}
                className={`group flex items-center justify-between p-2.5 rounded-sm text-xs cursor-pointer transition ${
                  activeConvId === c.id
                    ? 'bg-[#191919] text-[#FFD700] font-medium border border-[#FFD700]/40'
                    : 'text-[#B8B8B8] hover:bg-[#191919] hover:text-[#F5F5F5]'
                }`}
              >
                <div className="flex items-center gap-2 truncate">
                  <FileText className="h-3.5 w-3.5 text-[#858585] shrink-0" />
                  <span className="truncate">{c.title}</span>
                </div>
                <button
                  onClick={(e) => handleDeleteConversation(e, c.id)}
                  className="opacity-0 group-hover:opacity-100 p-1 text-[#858585] hover:text-rose-400 rounded transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Main Chat Interface */}
      <div className="flex-1 flex flex-col h-full overflow-hidden bg-[#000000] relative">
        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto custom-scrollbar p-4 sm:p-6 space-y-6">
          {messages.length === 0 ? (
            <div className="min-h-full flex flex-col items-center justify-center text-center max-w-2xl mx-auto p-4 sm:p-6">
              <div className="h-12 w-12 rounded-sm bg-[#FFD700]/15 border border-[#FFD700]/40 text-[#FFD700] flex items-center justify-center mb-4">
                <Sparkles className="h-6 w-6" />
              </div>
              <h2 className="text-lg font-bold text-[#F5F5F5]">Ask CampusMind AI</h2>
              <p className="mt-1.5 text-xs text-[#B8B8B8] leading-relaxed max-w-md">
                Ask about BMSIT&amp;M attendance, examinations, placements, hostel, fees, or library rules.
              </p>

              {/* Try asking suggested questions */}
              <div className="mt-6 w-full text-left bg-[#111111] border border-[#303030] rounded-sm p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#FFD700]">
                    Try asking
                  </span>
                  <span className="text-[11px] text-[#858585]">Click any question to send</span>
                </div>

                {/* Category Tabs */}
                <div className="flex flex-wrap gap-1.5">
                  {DEMO_QUESTION_CATEGORIES.map((cat) => (
                    <button
                      type="button"
                      key={cat.id}
                      onClick={() => setActiveDemoCat(cat.id)}
                      className={`px-2.5 py-1 rounded-sm text-[11px] font-semibold transition ${
                        activeDemoCat === cat.id
                          ? 'bg-[#FFD700] text-[#000000]'
                          : 'bg-[#191919] border border-[#303030] text-[#B8B8B8] hover:border-[#FFE44D]/60 hover:text-[#FFE44D]'
                      }`}
                    >
                      {cat.label}
                    </button>
                  ))}
                </div>

                {/* Clickable Question Chips */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                  {(DEMO_QUESTION_CATEGORIES.find((c) => c.id === activeDemoCat) || DEMO_QUESTION_CATEGORIES[0]).questions.map(
                    (q) => (
                      <button
                        type="button"
                        key={q}
                        disabled={isLoading}
                        onClick={() => {
                          setInputMessage(q);
                          handleSendMessage(q);
                        }}
                        className="text-left p-2.5 rounded-sm bg-[#191919] border border-[#303030] hover:border-[#FFE44D]/60 hover:text-[#FFE44D] text-xs text-[#F5F5F5] transition disabled:opacity-50"
                      >
                        {q}
                      </button>
                    )
                  )}
                </div>
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-3xl rounded-sm p-4 sm:p-5 ${
                    m.role === 'user'
                      ? 'bg-[#FFD700] text-[#000000] font-medium rounded-br-none'
                      : 'bg-[#111111] border border-[#303030] text-[#F5F5F5] rounded-bl-none'
                  }`}
                >
                  {/* Status header for assistant (Admin view only) */}
                  {m.role === 'assistant' && isAdminMode && (
                    <div className="flex items-center justify-between border-b border-[#303030] pb-2 mb-3">
                      <div className="flex items-center gap-2">
                        {getStatusBadge(m.answer_status)}
                        {m.latency_ms ? (
                          <span className="flex items-center gap-1 text-[11px] text-[#858585]">
                            <Clock className="h-3 w-3" />
                            {m.latency_ms} ms
                          </span>
                        ) : null}
                      </div>

                      <button
                        onClick={() => setFeedbackMsgId(m.id)}
                        className="text-[11px] text-[#858585] hover:text-[#FFE44D] transition flex items-center gap-1"
                      >
                        <Star className="h-3 w-3" />
                        Rate
                      </button>
                    </div>
                  )}

                  {/* Body Text */}
                  <div className="text-xs sm:text-sm leading-relaxed space-y-1">
                    {m.role === 'assistant' ? (
                      renderAssistantMarkdown(m.content)
                    ) : (
                      <div className="whitespace-pre-wrap">{m.content}</div>
                    )}
                  </div>

                  {/* Reasoning Steps Accordion (Admin view only) */}
                  {m.role === 'assistant' && isAdminMode && m.reasoning_steps && m.reasoning_steps.length > 0 && (
                    <div className="mt-4 border-t border-[#303030] pt-2">
                      <button
                        onClick={() => toggleReasoning(m.id)}
                        className="text-[11px] font-semibold text-[#B8B8B8] hover:text-[#FFE44D] flex items-center gap-1 transition"
                      >
                        <ChevronRight
                          className={`h-3.5 w-3.5 transition-transform ${
                            expandedReasoning[m.id] ? 'rotate-90' : ''
                          }`}
                        />
                        Agent Reasoning Trace ({m.reasoning_steps.length} steps)
                      </button>

                      {expandedReasoning[m.id] && (
                        <div className="mt-2 p-2.5 rounded-sm bg-[#191919] border border-[#303030] space-y-1.5 text-[11px] text-[#B8B8B8] font-mono">
                          {m.reasoning_steps.map((step, idx) => (
                            <div key={idx} className="flex items-start gap-1.5">
                              <span className="text-[#FFD700] shrink-0">[{idx + 1}]</span>
                              <span>{step}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Separate Expandable Evidence Explorer Component */}
                  {m.role === 'assistant' && m.citations && m.citations.length > 0 && (
                    <div className="mt-4 border-t border-[#303030] pt-3">
                      <button
                        type="button"
                        onClick={() => toggleEvidence(m.id)}
                        className="w-full flex items-center justify-between text-[11px] font-bold text-[#B8B8B8] hover:text-[#FFE44D] uppercase tracking-wider transition"
                      >
                        <span className="flex items-center gap-1.5">
                          <BookOpen className="h-3.5 w-3.5 text-[#FFD700]" />
                          Evidence Explorer ({m.citations.length} source{m.citations.length > 1 ? 's' : ''})
                        </span>
                        <span className="flex items-center gap-1 text-[10px] font-medium normal-case text-[#FFD700]">
                          {expandedEvidence[m.id] ? 'Hide sources' : 'View supporting sources'}
                          <ChevronRight
                            className={`h-3.5 w-3.5 transition-transform ${
                              expandedEvidence[m.id] ? 'rotate-90' : ''
                            }`}
                          />
                        </span>
                      </button>

                      {expandedEvidence[m.id] && (
                        <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {m.citations.map((c, i) => (
                            <button
                              type="button"
                              key={i}
                              onClick={() => setSelectedCitation(c)}
                              className="text-left p-2.5 rounded-sm border border-[#303030] bg-[#191919] hover:border-[#FFE44D]/60 transition cursor-pointer flex flex-col justify-between"
                            >
                              <div>
                                <div className="font-semibold text-xs text-[#F5F5F5] truncate">
                                  {c.document_title}
                                </div>
                                {c.filename && (
                                  <div className="text-[10px] text-[#858585] truncate">
                                    {c.filename}
                                  </div>
                                )}
                                <div className="text-[11px] text-[#FFD700] font-medium mt-0.5">
                                  Page {c.page_number} • {c.section_title || 'General'}
                                </div>
                                <p className="text-[11px] text-[#B8B8B8] mt-1 line-clamp-2">
                                  &ldquo;{c.snippet}&rdquo;
                                </p>
                              </div>
                              <div className="text-[10px] text-[#858585] mt-2 flex items-center justify-between">
                                <span>{c.academic_year || 'Institutional Record'}</span>
                                <span className="text-[#FFD700] font-medium flex items-center gap-0.5">
                                  Inspect <ExternalLink className="h-2.5 w-2.5" />
                                </span>
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {isLoading && (
            <div className="flex items-start">
              <div className="max-w-md rounded-sm p-4 bg-[#111111] border border-[#303030] flex items-center gap-3">
                <div className="h-4 w-4 border-2 border-[#FFD700] border-t-transparent rounded-full animate-spin" />
                <span className="text-xs text-[#B8B8B8] font-medium">
                  Retrieving evidence &amp; verifying claims...
                </span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input Bar */}
        <div className="p-3 sm:p-4 bg-[#0B0B0B] border-t border-[#303030] space-y-2">
          {messages.length > 0 && (
            <div className="max-w-4xl mx-auto">
              <div className="flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setShowTryAsking((prev) => !prev)}
                  className="text-[11px] font-semibold text-[#FFD700] hover:text-[#FFE44D] inline-flex items-center gap-1 transition"
                >
                  <Sparkles className="h-3 w-3" />
                  <span>{showTryAsking ? 'Hide suggested questions' : 'Try asking'}</span>
                </button>
              </div>

              {showTryAsking && (
                <div className="mt-2 p-3 rounded-sm bg-[#111111] border border-[#303030] space-y-2">
                  <div className="flex flex-wrap gap-1.5">
                    {DEMO_QUESTION_CATEGORIES.map((cat) => (
                      <button
                        type="button"
                        key={cat.id}
                        onClick={() => setActiveDemoCat(cat.id)}
                        className={`px-2 py-0.5 rounded-sm text-[11px] font-semibold transition ${
                          activeDemoCat === cat.id
                            ? 'bg-[#FFD700] text-[#000000]'
                            : 'bg-[#191919] border border-[#303030] text-[#B8B8B8] hover:text-[#FFE44D]'
                        }`}
                      >
                        {cat.label}
                      </button>
                    ))}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(DEMO_QUESTION_CATEGORIES.find((c) => c.id === activeDemoCat) || DEMO_QUESTION_CATEGORIES[0]).questions.map(
                      (q) => (
                        <button
                          type="button"
                          key={q}
                          disabled={isLoading}
                          onClick={() => {
                            setShowTryAsking(false);
                            setInputMessage(q);
                            handleSendMessage(q);
                          }}
                          className="text-left px-2.5 py-1.5 rounded-sm bg-[#191919] border border-[#303030] hover:border-[#FFE44D]/60 hover:text-[#FFE44D] text-[11px] text-[#F5F5F5] transition disabled:opacity-50"
                        >
                          {q}
                        </button>
                      )
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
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
              className="flex-1 px-4 py-2.5 rounded-sm border border-[#303030] text-xs sm:text-sm text-[#F5F5F5] placeholder-[#858585] focus:outline-none focus:ring-1 focus:ring-[#FFD700] focus:border-[#FFD700] transition bg-[#191919]"
            />
            <button
              type="submit"
              disabled={!inputMessage.trim() || isLoading}
              className="p-2.5 sm:px-4 sm:py-2.5 rounded-sm bg-[#FFD700] text-[#000000] font-semibold text-xs hover:bg-[#FFE44D] disabled:opacity-50 transition flex items-center gap-1.5"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </div>
      </div>

      {/* Evidence Explorer Drawer (Accessible to all users) */}
      {selectedCitation && (
        <div className="fixed inset-y-0 right-0 w-full sm:w-96 bg-[#111111] text-[#F5F5F5] border-l border-[#303030] z-50 flex flex-col p-6">
          <div className="flex items-center justify-between border-b border-[#303030] pb-4 mb-4">
            <div className="flex items-center gap-2 text-[#FFD700] font-semibold text-sm">
              <BookOpen className="h-4 w-4" />
              Evidence Explorer
            </div>
            <button
              onClick={() => setSelectedCitation(null)}
              className="p-1 rounded-sm text-[#858585] hover:text-[#F5F5F5] hover:bg-[#191919] transition"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="space-y-4 flex-1 overflow-y-auto custom-scrollbar">
            <div>
              <span className="text-[11px] font-bold text-[#858585] uppercase tracking-wider">
                Document Title
              </span>
              <h3 className="font-bold text-[#F5F5F5] text-sm mt-0.5">
                {selectedCitation.document_title}
              </h3>
              {selectedCitation.filename && (
                <p className="text-xs text-[#858585] mt-0.5 break-all">
                  File: <span className="font-mono text-[#B8B8B8]">{selectedCitation.filename}</span>
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                <span className="text-[#858585] text-[10px] block">PAGE NUMBER</span>
                <span className="font-bold text-[#FFD700]">
                  Page {selectedCitation.page_number}
                </span>
              </div>
              <div className="p-2.5 rounded-sm bg-[#191919] border border-[#303030]">
                <span className="text-[#858585] text-[10px] block">RELEVANCE</span>
                <span className="font-bold text-emerald-400">
                  {(selectedCitation.relevance_score * 100).toFixed(0)}% Match
                </span>
              </div>
            </div>

            {(selectedCitation.academic_year || selectedCitation.version) && (
              <div className="flex items-center gap-2 text-[11px] text-[#B8B8B8]">
                {selectedCitation.academic_year && (
                  <span className="px-2 py-0.5 rounded bg-[#191919] border border-[#303030]">
                    Year: {selectedCitation.academic_year}
                  </span>
                )}
                {selectedCitation.version && (
                  <span className="px-2 py-0.5 rounded bg-[#191919] border border-[#303030]">
                    Version: v{selectedCitation.version}
                  </span>
                )}
              </div>
            )}

            <div>
              <span className="text-[11px] font-bold text-[#858585] uppercase tracking-wider">
                Section Heading
              </span>
              <div className="text-xs font-semibold text-[#F5F5F5] mt-1">
                {selectedCitation.section_title || 'General Clause'}
              </div>
            </div>

            <div>
              <span className="text-[11px] font-bold text-[#858585] uppercase tracking-wider">
                Extracted Passage
              </span>
              <div className="mt-1 p-3 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#B8B8B8] leading-relaxed font-mono">
                {selectedCitation.snippet}
              </div>
            </div>

            {selectedCitation.source_url && (
              <a
                href={selectedCitation.source_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between p-3 rounded-sm bg-[#FFD700]/15 border border-[#FFD700]/40 text-xs font-semibold text-[#FFD700] hover:bg-[#FFD700]/25 hover:text-[#FFE44D] transition"
              >
                <span>Open Original Source URL</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}

            <div className="p-3 rounded-sm bg-[#191919] border border-[#303030] text-[11px] text-[#B8B8B8] flex items-start gap-2">
              <Info className="h-4 w-4 shrink-0 text-[#FFD700] mt-0.5" />
              <span>
                This passage was retrieved from official BMSIT&amp;M records and verified against the answer.
              </span>
            </div>
          </div>
        </div>
      )}

      {/* User Feedback Dialog Modal */}
      {feedbackMsgId && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#111111] rounded-sm max-w-sm w-full p-6 shadow-2xl border border-[#303030]">
            <h3 className="font-bold text-[#F5F5F5] text-sm">Rate Answer Quality</h3>
            <p className="text-xs text-[#B8B8B8] mt-1">
              Your evaluation helps benchmark answer faithfulness and citation accuracy.
            </p>

            {feedbackSuccess ? (
              <div className="mt-4 p-3 rounded-sm bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs text-center font-medium">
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
                        feedbackRating >= star ? 'text-[#FFD700]' : 'text-[#303030]'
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
                  className="w-full p-2.5 rounded-sm bg-[#191919] border border-[#303030] text-xs text-[#F5F5F5] placeholder-[#858585] focus:outline-none focus:ring-1 focus:ring-[#FFD700]"
                  rows={3}
                />

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    onClick={() => setFeedbackMsgId(null)}
                    className="px-3 py-1.5 rounded-sm text-xs text-[#B8B8B8] hover:bg-[#191919] hover:text-[#F5F5F5] font-medium transition"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleFeedbackSubmit}
                    className="px-3 py-1.5 rounded-sm text-xs bg-[#FFD700] text-[#000000] font-semibold hover:bg-[#FFE44D] transition"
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
    <Suspense fallback={<div className="p-12 text-center text-xs text-[#858585]">Initializing Knowledge Assistant...</div>}>
      <ChatContent />
    </Suspense>
  );
}
