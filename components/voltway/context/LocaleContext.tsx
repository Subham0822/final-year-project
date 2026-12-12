import React, { createContext, useContext, useEffect, useState } from 'react';
import { translateUiText } from '../lib/translations';

export type Locale = 'en' | 'hi' | 'bn';
const LocaleContext = createContext<{ locale: Locale; setLocale: (locale: Locale) => void }>({ locale: 'en', setLocale: () => {} });

function savedLocale(): Locale {
  try {
    const value = localStorage.getItem('voltpath-locale');
    return value === 'hi' || value === 'bn' ? value : 'en';
  } catch { return 'en'; }
}

export function LocaleProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocale] = useState<Locale>(savedLocale);
  const originalsRef = React.useRef(new WeakMap<Text, { original: string; rendered: string }>());
  const attributesRef = React.useRef(new WeakMap<Element, Map<string, { original: string; rendered: string }>>());
  useEffect(() => {
    document.documentElement.lang = locale;
    try { localStorage.setItem('voltpath-locale', locale); } catch { /* Storage may be disabled. */ }
    const originals = originalsRef.current;
    const attributes = attributesRef.current;
    let applying = false;
    const translate = (value: string) => {
      const trimmed = value.trim();
      const translated = translateUiText(locale, trimmed);
      return value.replace(trimmed, translated);
    };
    const visit = (root: Node) => {
      if (root instanceof Text) {
        const parent = root.parentElement;
        if (!parent || parent.closest('script,style,code,pre,[data-no-translate]')) return;
        const previous = originals.get(root);
        const original = previous && root.textContent === previous.rendered ? previous.original : root.textContent || '';
        const next = translate(original);
        originals.set(root, { original, rendered: next });
        if (root.textContent !== next) root.textContent = next;
        return;
      }
      if (!(root instanceof Element)) return;
      if (root.matches('script,style,code,pre,[data-no-translate]')) return;
      const names = ['placeholder', 'aria-label', 'title'];
      let originalAttrs = attributes.get(root);
      if (!originalAttrs) { originalAttrs = new Map(); attributes.set(root, originalAttrs); }
      for (const name of names) {
        const current = root.getAttribute(name);
        if (current === null) continue;
        const previous = originalAttrs.get(name);
        const original = previous && current === previous.rendered ? previous.original : current;
        const next = translate(original);
        originalAttrs.set(name, { original, rendered: next });
        if (current !== next) root.setAttribute(name, next);
      }
      for (const child of root.childNodes) visit(child);
    };
    const observer = new MutationObserver(records => {
      if (applying) return;
      applying = true;
      observer.disconnect();
      for (const record of records) {
        if (record.type === 'childList') {
          for (const node of record.addedNodes) visit(node);
        } else {
          visit(record.target);
        }
      }
      observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true,
        attributeFilter: ['placeholder', 'aria-label', 'title'] });
      applying = false;
    });
    visit(document.body);
    observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true,
      attributeFilter: ['placeholder', 'aria-label', 'title'] });
    return () => observer.disconnect();
  }, [locale]);
  return <LocaleContext.Provider value={{ locale, setLocale }}>{children}</LocaleContext.Provider>;
}

export const useLocale = () => useContext(LocaleContext);

export function LanguageSelect() {
  const { locale, setLocale } = useLocale();
  return <label className="vp-language"><span>{locale === 'hi' ? 'भाषा' : locale === 'bn' ? 'ভাষা' : 'Language'}</span>
    <select value={locale} onChange={event => setLocale(event.target.value as Locale)} aria-label="Language" data-no-translate>
      <option value="en">English</option><option value="hi">हिन्दी</option><option value="bn">বাংলা</option>
    </select>
  </label>;
}
