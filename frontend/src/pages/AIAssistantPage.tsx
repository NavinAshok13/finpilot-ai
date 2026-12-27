import React, { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Sparkles, Send, Loader2, ShieldAlert } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Badge } from '../components/ui';

interface ChatMsg {
  role: 'user' | 'assistant';
  content: string;
  provider?: string;
  dateRange?: string;
  disclaimer?: string;
}

const SAMPLE_QUESTIONS = [
  'How much did I spend today?',
  'Where did most of my money go this month?',
  'How much did I spend on food last week?',
  'Which subscriptions are recurring?',
  'Am I spending more than last month?',
  'Which expense category increased the most?',
  'How much money can I safely allocate to my savings goal?',
  'What are my upcoming financial commitments?',
];

export const AIAssistantPage: React.FC = () => {
  const { data: insightsData } = useQuery({
    queryKey: ['ai', 'insights'],
    queryFn: () => apiFetch('/ai/insights'),
  });

  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<ChatMsg[]>([]);

  const chatMut = useMutation({
    mutationFn: (message: string) =>
      apiFetch('/ai/chat', { method: 'POST', body: JSON.stringify({ message }) }),
    onSuccess: (res: any) => {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          provider: res.provider,
          dateRange: res.date_range,
          disclaimer: res.disclaimer,
        },
      ]);
    },
    onError: (err: Error) => {
      setMessages((prev) => [...prev, { role: 'assistant', content: `Error: ${err.message}` }]);
    },
  });

  const sendQuestion = (q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setMessages((prev) => [...prev, { role: 'user', content: trimmed }]);
    setInput('');
    chatMut.mutate(trimmed);
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Sparkles className="h-6 w-6 text-brand-500" />
            AI Financial Assistant
          </h1>
          <p className="text-sm text-slate-500">All numbers are computed deterministically from your recorded backend data.</p>
        </div>
        <Badge variant={insightsData?.llm_configured ? 'success' : 'warning'}>
          {insightsData?.llm_configured ? 'LLM API Configured' : 'Rule-Based Fallback Active'}
        </Badge>
      </div>

      {!insightsData?.llm_configured && (
        <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 dark:border-amber-900/50 dark:bg-amber-950/30 p-4 text-xs text-amber-800 dark:text-amber-200">
          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <strong>LLM API key not configured.</strong> The assistant is running in honest deterministic rule-based mode using your real database records. To enable natural-language LLM explanations, set <code>LLM_API_KEY</code> in the backend <code>.env</code> file.
          </div>
        </div>
      )}

      <div className="card p-5 space-y-4 min-h-[380px] flex flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto max-h-[480px] pr-1">
          {messages.length === 0 ? (
            <div className="py-8 space-y-4">
              <p className="text-center text-sm text-slate-500">Try asking one of these questions about your recorded finances:</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {SAMPLE_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendQuestion(q)}
                    className="text-left rounded-xl border border-slate-200 dark:border-slate-700 px-3.5 py-2.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-brand-50 dark:hover:bg-brand-950/30 hover:border-brand-300 transition"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m, idx) => (
              <div key={idx} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${
                    m.role === 'user'
                      ? 'bg-brand-500 text-white'
                      : 'bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100'
                  }`}
                >
                  {m.content}
                  {m.dateRange && (
                    <div className="mt-2 pt-2 border-t border-slate-200/70 dark:border-slate-700 text-[11px] text-slate-500 dark:text-slate-400">
                      Date range: {m.dateRange} • Source: {m.provider}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          {chatMut.isPending && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-brand-500" /> Calculating from your records...
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion(input);
          }}
          className="flex gap-2 pt-3 border-t border-slate-200 dark:border-slate-800"
        >
          <input
            className="input flex-1"
            placeholder="Ask about your spending, budget, subscriptions, or upcoming EMIs..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button type="submit" disabled={chatMut.isPending || !input.trim()} className="btn-primary">
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </div>
  );
};
