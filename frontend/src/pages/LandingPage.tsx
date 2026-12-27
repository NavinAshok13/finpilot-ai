import React from 'react';
import { Link } from 'react-router-dom';
import {
  ShieldCheck,
  PieChart,
  UploadCloud,
  Sparkles,
  Smartphone,
  Wallet,
  Lock,
  ArrowRight,
  CheckCircle2,
} from 'lucide-react';

const FEATURES = [
  {
    icon: Wallet,
    title: 'Accurate Accounting',
    desc: 'ATM withdrawals move money to cash-in-hand and internal transfers never inflate your expenses.',
  },
  {
    icon: UploadCloud,
    title: 'CSV & PDF Statement Imports',
    desc: 'Upload weekly bank statements with column mapping, preview editing, and duplicate detection.',
  },
  {
    icon: PieChart,
    title: 'Smart Allocation & Daily Limits',
    desc: 'Plan fixed commitments, savings targets, and watch your daily spending allowance adapt in real time.',
  },
  {
    icon: Sparkles,
    title: 'Honest AI Insights',
    desc: 'Ask questions backed by deterministic backend math—never fabricated balances or invented figures.',
  },
  {
    icon: Smartphone,
    title: 'Optional Android SMS Sync',
    desc: 'Permission-based companion app that ignores OTPs and personal messages. 100% optional.',
  },
  {
    icon: Lock,
    title: 'Private by Design',
    desc: 'No forced bank linking, bcrypt password hashing, strict user isolation, and full CSV export.',
  },
];

export const LandingPage: React.FC = () => (
  <div className="min-h-screen bg-gradient-to-b from-white via-slate-50 to-indigo-50/40 dark:from-slate-950 dark:via-slate-900 dark:to-slate-950">
    <header className="max-w-7xl mx-auto px-6 py-5 flex items-center justify-between">
      <div className="flex items-center gap-2.5">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500 text-white shadow-sm">
          <ShieldCheck className="h-5 w-5" />
        </div>
        <span className="text-lg font-bold tracking-tight text-slate-900 dark:text-white">FinPilot AI</span>
      </div>
      <div className="flex items-center gap-3">
        <Link to="/login" className="btn-secondary">Sign in</Link>
        <Link to="/register" className="btn-primary">Get started</Link>
      </div>
    </header>

    <main className="max-w-7xl mx-auto px-6 pt-16 pb-24">
      <div className="max-w-3xl mx-auto text-center">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 dark:bg-brand-900/40 px-3.5 py-1 text-xs font-semibold text-brand-700 dark:text-brand-100">
          <CheckCircle2 className="h-3.5 w-3.5" />
          No bank account linking required
        </span>
        <h1 className="mt-6 text-4xl sm:text-6xl font-bold tracking-tight text-slate-900 dark:text-white leading-tight">
          Master every rupee, bill, goal, and investment in one place.
        </h1>
        <p className="mt-6 text-lg text-slate-600 dark:text-slate-300 leading-relaxed">
          FinPilot AI brings together manual tracking, UPI/cash expense logs, weekly bank statement imports,
          monthly budget allocation, EMI tracking, and grounded AI financial insights—built for salaried employees,
          freelancers, and students.
        </p>
        <div className="mt-9 flex flex-wrap justify-center gap-4">
          <Link to="/register" className="btn-primary px-6 py-3 text-base">
            Create free account
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link to="/login" className="btn-secondary px-6 py-3 text-base">
            Sign in to dashboard
          </Link>
        </div>
      </div>

      <section className="mt-20 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {FEATURES.map(({ icon: Icon, title, desc }) => (
          <div key={title} className="card p-6">
            <div className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 dark:bg-brand-900/40 text-brand-600 dark:text-brand-100 mb-4">
              <Icon className="h-5 w-5" />
            </div>
            <h3 className="text-base font-semibold text-slate-900 dark:text-white">{title}</h3>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400 leading-relaxed">{desc}</p>
          </div>
        ))}
      </section>

      <section className="mt-20 card p-8 bg-slate-900 text-white border-0">
        <div className="max-w-3xl">
          <h2 className="text-2xl font-bold">Security & Privacy First</h2>
          <p className="mt-3 text-sm text-slate-300 leading-relaxed">
            Your financial records are isolated per user, protected with bcrypt password hashing and JWT token authentication,
            and never shared across accounts. Optional Android SMS detection is disabled by default, requires explicit OS permission,
            and strictly discards OTPs, login codes, and unrelated personal conversations.
          </p>
          <div className="mt-6 flex flex-wrap gap-6 text-xs text-slate-300">
            <span className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-400" />Decimal-safe INR accounting</span>
            <span className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-400" />Export or delete data anytime</span>
            <span className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-400" />No hidden paid API lock-in</span>
          </div>
        </div>
      </section>
    </main>

    <footer className="border-t border-slate-200 dark:border-slate-800 py-6 text-center text-xs text-slate-500">
      FinPilot AI — Personal Finance Management Platform
    </footer>
  </div>
);
