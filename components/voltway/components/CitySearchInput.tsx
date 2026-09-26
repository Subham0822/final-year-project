import React, { useState, useRef, useEffect, useCallback } from 'react';
import { CITY_LABELS, CITY_ALIASES, CityLabel } from '../lib/cities';
import { ChevronRight, X, Search } from 'lucide-react';

interface CitySearchInputProps {
  value: string;
  onChange: (city: string) => void;
  disabled?: boolean;
  placeholder?: string;
  /** Cities to exclude from the dropdown (e.g. the other endpoint) */
  exclude?: string[];
}

export const CitySearchInput: React.FC<CitySearchInputProps> = ({
  value,
  onChange,
  disabled = false,
  placeholder = 'Search city…',
  exclude = [],
}) => {
  const [query, setQuery] = useState('');
  const [isOpen, setIsOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const searchable = [...CITY_LABELS, ...Object.keys(CITY_ALIASES)] as string[];
const filtered = searchable
  .filter(
    (city) =>
      !exclude.includes(city) &&
      city.toLowerCase().includes(query.toLowerCase())
  )
  .slice(0, 12);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
        setQuery('');
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  // Reset highlight when filtered list changes
  useEffect(() => {
    setHighlightedIndex(0);
  }, [query]);

  // Scroll highlighted item into view
  useEffect(() => {
    if (isOpen && listRef.current) {
      const items = listRef.current.querySelectorAll('[data-city-option]');
      items[highlightedIndex]?.scrollIntoView({ block: 'nearest' });
    }
  }, [highlightedIndex, isOpen]);

  const selectCity = useCallback(
    (city: string) => {
      onChange(city);
      setQuery('');
      setIsOpen(false);
      inputRef.current?.blur();
    },
    [onChange]
  );

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (!isOpen) {
      if (e.key === 'ArrowDown' || e.key === 'Enter') {
        setIsOpen(true);
        e.preventDefault();
      }
      return;
    }

    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault();
        setHighlightedIndex((i) => Math.min(i + 1, filtered.length - 1));
        break;
      case 'ArrowUp':
        e.preventDefault();
        setHighlightedIndex((i) => Math.max(i - 1, 0));
        break;
      case 'Enter':
        e.preventDefault();
        if (filtered[highlightedIndex]) {
          selectCity(filtered[highlightedIndex]);
        }
        break;
      case 'Escape':
        e.preventDefault();
        setIsOpen(false);
        setQuery('');
        break;
      case 'Tab':
        setIsOpen(false);
        setQuery('');
        break;
    }
  };

  const handleFocus = () => {
    setIsOpen(true);
  };

  const handleClear = (e: React.MouseEvent) => {
    e.stopPropagation();
    setQuery('');
    inputRef.current?.focus();
  };

  return (
    <div ref={containerRef} className="relative">
      <div className="relative">
        <input
          ref={inputRef}
          type="text"
          value={isOpen ? query : value}
          onChange={(e) => {
            setQuery(e.target.value);
            if (!isOpen) setIsOpen(true);
          }}
          onFocus={handleFocus}
          onKeyDown={handleKeyDown}
          placeholder={isOpen ? placeholder : (value || placeholder)}
          disabled={disabled}
          autoComplete="off"
          className="w-full bg-slate-50 border border-slate-200 py-3 px-4 pr-10 rounded-xl text-sm font-semibold text-slate-900 outline-none focus:bg-white focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition-all appearance-none cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
        />

        {/* Right-side icon: clear button or chevron */}
        <div className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400">
          {isOpen && query.length > 0 ? (
            <button
              type="button"
              onClick={handleClear}
              className="p-0.5 hover:text-slate-600 transition-colors cursor-pointer"
              tabIndex={-1}
            >
              <X size={16} />
            </button>
          ) : (
            <ChevronRight
              size={18}
              className={`transition-transform duration-200 ${isOpen ? 'rotate-90' : 'rotate-90'}`}
            />
          )}
        </div>
      </div>

      {/* Dropdown */}
      {isOpen && (
        <div
          ref={listRef}
          className="absolute left-0 right-0 mt-1.5 bg-white border border-slate-200 rounded-xl shadow-lg shadow-slate-200/60 z-30 max-h-60 overflow-y-auto overscroll-contain"
          role="listbox"
        >
          {filtered.length === 0 ? (
            <div className="px-4 py-3 text-xs text-slate-400 text-center">
              No cities match &ldquo;{query}&rdquo;
            </div>
          ) : (
            filtered.map((city, idx) => (
              <div
                key={city}
                data-city-option
                role="option"
                aria-selected={city === value}
                onClick={() => selectCity(city)}
                onMouseEnter={() => setHighlightedIndex(idx)}
                className={`flex items-center justify-between px-4 py-2.5 text-sm cursor-pointer transition-colors ${
                  idx === highlightedIndex
                    ? 'bg-blue-50 text-blue-700'
                    : 'text-slate-700 hover:bg-slate-50'
                } ${city === value ? 'font-semibold' : 'font-medium'}`}
              >
                <span>{city}</span>
                {city === value && (
                  <span className="text-[10px] font-bold text-blue-500 uppercase tracking-wider">
                    Selected
                  </span>
                )}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};
