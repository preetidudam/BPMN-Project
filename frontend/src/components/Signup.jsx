import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { 
  AlertCircle, 
  Loader2, 
  Sun, 
  Moon
} from 'lucide-react';

export default function Signup() {
  const { signup, setAuthView, setAuthSuccessMessage } = useAuth();
  const { isDark, toggleTheme } = useTheme();

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    const cleanName = name.trim();
    const cleanEmail = email.trim();

    if (!cleanName || cleanName.length < 2) {
      setError('Please enter your full name (minimum 2 characters).');
      return;
    }

    const emailRegex = /^[\w.-]+@[\w.-]+\.\w+$/;
    if (!cleanEmail || !emailRegex.test(cleanEmail)) {
      setError('Please enter a valid email address.');
      return;
    }

    if (!password || password.length < 6) {
      setError('Password must be at least 6 characters long.');
      return;
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match. Please re-enter.');
      return;
    }

    setLoading(true);
    try {
      await signup(cleanName, cleanEmail, password);
      // Account created successfully: redirect to Login with clear feedback message
      setAuthSuccessMessage('Account created successfully. Please log in to continue.');
      setAuthView('login');
    } catch (err) {
      setError(err.message || 'Account registration failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-white dark:bg-[#0b0f19] text-slate-900 dark:text-slate-100 flex flex-col justify-center items-center px-4 sm:px-6 py-12 selection:bg-[#007074] selection:text-white transition-colors duration-200 font-sans">
      
      {/* Theme Toggle Button (Top Right corner) */}
      <div className="fixed top-5 right-5 z-20">
        <button
          type="button"
          onClick={toggleTheme}
          className="p-2 rounded-full text-slate-400 hover:text-slate-700 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
          title={isDark ? 'Switch to Light Theme' : 'Switch to Dark Theme'}
          aria-label="Toggle Theme"
        >
          {isDark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-600" />}
        </button>
      </div>

      {/* Main Signup Form Container */}
      <div className="w-full max-w-[420px] space-y-7">
        
        {/* 1. BPMN Studio Brand Logo & Name */}
        <div className="flex items-center gap-2.5">
          <svg 
            className="w-6 h-6 text-[#007074] dark:text-[#2dd4bf]" 
            viewBox="0 0 24 24" 
            fill="none" 
            stroke="currentColor" 
            strokeWidth="2.2" 
            strokeLinecap="round" 
            strokeLinejoin="round"
          >
            <circle cx="5" cy="6" r="3" />
            <circle cx="5" cy="18" r="3" />
            <circle cx="19" cy="12" r="3" />
            <line x1="8" y1="6" x2="16" y2="10.5" />
            <line x1="8" y1="18" x2="16" y2="13.5" />
          </svg>
          <span className="text-lg font-bold tracking-tight text-slate-900 dark:text-white">
            BPMN <span className="text-[#007074] dark:text-[#2dd4bf]">Studio</span>
          </span>
        </div>

        {/* 2. Create Account Heading & Subtitle */}
        <div className="space-y-2">
          <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900 dark:text-white tracking-tight">
            Create account
          </h1>
          <p className="text-sm sm:text-base text-slate-500 dark:text-slate-400 leading-relaxed">
            Get started with your enterprise BPMN workspace.
          </p>
        </div>

        {/* 3. Error Alert Banner */}
        {error && (
          <div className="p-3.5 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900/50 flex items-start gap-2.5 text-rose-700 dark:text-rose-300 text-xs">
            <AlertCircle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
            <span className="font-medium">{error}</span>
          </div>
        )}

        {/* 4. Signup Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          
          {/* Full Name */}
          <div className="space-y-1.5">
            <label className="block text-xs sm:text-sm font-semibold text-slate-900 dark:text-slate-200">
              Full Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Sara Jenkins"
              autoComplete="name"
              disabled={loading}
              className="w-full px-3.5 py-2.5 sm:py-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-hidden focus:border-[#007074] dark:focus:border-[#2dd4bf] focus:ring-1 focus:ring-[#007074] dark:focus:ring-[#2dd4bf] text-sm transition shadow-2xs"
            />
          </div>

          {/* Email Field */}
          <div className="space-y-1.5">
            <label className="block text-xs sm:text-sm font-semibold text-slate-900 dark:text-slate-200">
              Work Email Address
            </label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              autoComplete="email"
              disabled={loading}
              className="w-full px-3.5 py-2.5 sm:py-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-hidden focus:border-[#007074] dark:focus:border-[#2dd4bf] focus:ring-1 focus:ring-[#007074] dark:focus:ring-[#2dd4bf] text-sm transition shadow-2xs"
            />
          </div>

          {/* Password Field */}
          <div className="space-y-1.5">
            <label className="block text-xs sm:text-sm font-semibold text-slate-900 dark:text-slate-200">
              Password
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 6 characters"
              autoComplete="new-password"
              disabled={loading}
              className="w-full px-3.5 py-2.5 sm:py-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-hidden focus:border-[#007074] dark:focus:border-[#2dd4bf] focus:ring-1 focus:ring-[#007074] dark:focus:ring-[#2dd4bf] text-sm transition shadow-2xs"
            />
          </div>

          {/* Confirm Password Field */}
          <div className="space-y-1.5">
            <label className="block text-xs sm:text-sm font-semibold text-slate-900 dark:text-slate-200">
              Confirm Password
            </label>
            <input
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter password"
              autoComplete="new-password"
              disabled={loading}
              className="w-full px-3.5 py-2.5 sm:py-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-hidden focus:border-[#007074] dark:focus:border-[#2dd4bf] focus:ring-1 focus:ring-[#007074] dark:focus:ring-[#2dd4bf] text-sm transition shadow-2xs"
            />
          </div>

          {/* Create Account Button */}
          <button
            type="submit"
            disabled={loading}
            className="w-full mt-2 py-3 px-4 rounded-lg bg-[#007074] hover:bg-[#005a5d] active:bg-[#00474a] text-white font-semibold text-sm transition shadow-xs flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
          >
            {loading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Creating Account...</span>
              </>
            ) : (
              <span>Create account</span>
            )}
          </button>

        </form>

        {/* 5. Switch to Login Footer */}
        <div className="pt-2 text-center">
          <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400">
            Already have an account?{' '}
            <button
              type="button"
              onClick={() => {
                setAuthSuccessMessage('');
                setAuthView('login');
              }}
              className="font-semibold text-[#007074] dark:text-[#2dd4bf] hover:underline cursor-pointer ml-1"
            >
              Sign in
            </button>
          </p>
        </div>

      </div>

    </div>
  );
}
