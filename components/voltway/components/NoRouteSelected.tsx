import React from 'react';
import { Brain } from 'lucide-react';
import { motion } from 'motion/react';

interface NoRouteSelectedProps {
  onReturn: () => void;
}

export const NoRouteSelected: React.FC<NoRouteSelectedProps> = ({ onReturn }) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.25 }}
    className="flex flex-col items-center justify-center p-20 min-h-[calc(100vh-5rem)] text-center space-y-8"
  >
    <div className="w-20 h-20 bg-slate-100 rounded-[2rem] flex items-center justify-center text-slate-300">
      <Brain size={36} />
    </div>
    <div className="space-y-2 max-w-sm">
      <h2 className="text-2xl font-black text-slate-900 tracking-tighter">No route selected</h2>
      <p className="text-slate-500 font-medium leading-relaxed">
        Choose a route on the Results page to run charging and efficiency analysis.
      </p>
    </div>
    <button
      type="button"
      onClick={onReturn}
      className="bg-slate-900 text-white px-10 py-5 rounded-2xl font-black uppercase tracking-widest shadow-xl shadow-slate-200 hover:scale-[1.02] transition-all"
    >
      Return to Results
    </button>
  </motion.div>
);
