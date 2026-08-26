import React from 'react';
import { AlertCircle } from 'lucide-react';
import { motion } from 'motion/react';

interface TripErrorStateProps {
  message: string;
  actionLabel?: string;
  onAction: () => void;
}

export const TripErrorState: React.FC<TripErrorStateProps> = ({
  message,
  actionLabel = 'Return to Planner',
  onAction,
}) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.25 }}
    className="flex flex-col items-center justify-center p-12 h-full min-h-[calc(100vh-4rem)] text-center space-y-6"
  >
    <div className="w-14 h-14 bg-red-50 rounded-2xl flex items-center justify-center text-red-500 border border-red-100">
      <AlertCircle size={28} />
    </div>
    <div className="space-y-1.5 max-w-md">
      <h2 className="text-xl font-bold text-slate-900 tracking-tight">Route Unavailable</h2>
      <p className="text-sm text-slate-500 font-normal leading-relaxed">{message}</p>
    </div>
    <button
      type="button"
      onClick={onAction}
      className="bg-slate-900 text-white px-6 py-3 rounded-xl font-semibold text-sm shadow-sm hover:bg-slate-800 transition-colors"
    >
      {actionLabel}
    </button>
  </motion.div>
);

