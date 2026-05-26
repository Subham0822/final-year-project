import React from 'react';
import { AlertTriangle } from 'lucide-react';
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
    className="flex flex-col items-center justify-center p-20 h-full min-h-[calc(100vh-5rem)] text-center space-y-8"
  >
    <div className="w-20 h-20 bg-red-50 rounded-[2rem] flex items-center justify-center text-red-500 ring-1 ring-red-100">
      <AlertTriangle size={36} />
    </div>
    <div className="space-y-3 max-w-md">
      <h2 className="text-2xl font-black text-slate-900 tracking-tighter">Route Unavailable</h2>
      <p className="text-slate-500 font-medium leading-relaxed">{message}</p>
    </div>
    <button
      type="button"
      onClick={onAction}
      className="bg-slate-900 text-white px-10 py-5 rounded-2xl font-black uppercase tracking-widest shadow-xl shadow-slate-200 hover:scale-[1.02] transition-all"
    >
      {actionLabel}
    </button>
  </motion.div>
);
