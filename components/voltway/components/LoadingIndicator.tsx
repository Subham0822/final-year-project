import React from 'react';
import { motion } from 'motion/react';

interface LoadingIndicatorProps {
  message: string;
  className?: string;
  size?: 'sm' | 'md';
  variant?: 'default' | 'inverse';
}

export const LoadingIndicator: React.FC<LoadingIndicatorProps> = ({
  message,
  className = '',
  size = 'sm',
  variant = 'default',
}) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    exit={{ opacity: 0 }}
    transition={{ duration: 0.2 }}
    className={`flex items-center gap-3 ${className}`}
    role="status"
    aria-live="polite"
    aria-busy="true"
  >
    <span
      className={`shrink-0 rounded-full border-2 animate-spin ${
        size === 'md' ? 'h-5 w-5' : 'h-4 w-4'
      } ${
        variant === 'inverse'
          ? 'border-white/25 border-t-white'
          : 'border-slate-200 border-t-blue-600'
      }`}
      aria-hidden
    />
    <span
      className={`font-bold uppercase tracking-widest ${
        size === 'md' ? 'text-[11px]' : 'text-[10px]'
      } ${variant === 'inverse' ? 'text-white/90 tracking-[0.2em]' : 'text-slate-500'}`}
    >
      {message}
    </span>
  </motion.div>
);

interface LoadingOverlayProps {
  message: string;
  className?: string;
}

export const LoadingOverlay: React.FC<LoadingOverlayProps> = ({ message, className = '' }) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    exit={{ opacity: 0 }}
    transition={{ duration: 0.2 }}
    className={`absolute inset-0 z-30 flex items-center justify-center bg-white/50 backdrop-blur-[1px] pointer-events-none ${className}`}
    role="status"
    aria-live="polite"
    aria-busy="true"
  >
    <div className="rounded-2xl border border-slate-100 bg-white/95 px-5 py-3 shadow-sm">
      <LoadingIndicator message={message} size="md" />
    </div>
  </motion.div>
);
