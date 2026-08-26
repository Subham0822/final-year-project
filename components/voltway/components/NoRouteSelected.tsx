import React from 'react';
import { MapPin } from 'lucide-react';
import { motion } from 'motion/react';

interface NoRouteSelectedProps {
  onReturn: () => void;
}

export const NoRouteSelected: React.FC<NoRouteSelectedProps> = ({ onReturn }) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.25 }}
    className="flex flex-col items-center justify-center p-12 min-h-[calc(100vh-4rem)] text-center space-y-6"
  >
    <div className="w-16 h-16 bg-slate-100 rounded-2xl flex items-center justify-center text-slate-400">
      <MapPin size={28} />
    </div>
    <div className="space-y-1.5 max-w-sm">
      <h2 className="text-xl font-bold text-slate-900 tracking-tight">No Route Selected</h2>
      <p className="text-sm text-slate-500 font-normal leading-relaxed">
        Select a route on the Route Options page to view detailed charging and energy analysis.
      </p>
    </div>
    <button
      type="button"
      onClick={onReturn}
      className="bg-slate-900 text-white px-6 py-3 rounded-xl font-semibold text-sm shadow-sm hover:bg-slate-800 transition-colors"
    >
      View Route Options
    </button>
  </motion.div>
);

