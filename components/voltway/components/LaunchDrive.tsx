import React from 'react';

/** Decorative, once per tab. Never covers the form or holds up navigation. */
export function LaunchDrive() {
  const [visible, setVisible] = React.useState(false);
  const claimed = React.useRef(false);
  React.useEffect(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (reduced.matches) return;
    try {
      if (!claimed.current && sessionStorage.getItem('voltpath-launch-seen')) return;
      sessionStorage.setItem('voltpath-launch-seen', 'yes');
    } catch { /* Still works when browser storage is unavailable. */ }
    claimed.current = true;
    setVisible(true);
    const stop = () => setVisible(false);
    reduced.addEventListener('change', stop);
    const timer = window.setTimeout(stop, 2600);
    return () => { window.clearTimeout(timer); reduced.removeEventListener('change', stop); };
  }, []);
  if (!visible) return null;
  return <div className="vp-launch-drive" aria-hidden="true">
    <div className="vp-launch-road" />
    <svg className="vp-launch-car" viewBox="0 0 96 44" fill="none">
      <path d="M12 27 19 14Q22 10 29 10H57Q62 10 67 16L75 23 85 26Q89 28 89 33V35H8V29Z" fill="#102d40" stroke="currentColor" strokeWidth="2" />
      <path d="M25 14H55L65 23H20Z" fill="#67e8f9" fillOpacity=".25" stroke="currentColor" />
      <path d="M43 14V23M76 28H86M12 28H18" stroke="currentColor" strokeWidth="2" />
      <circle cx="25" cy="35" r="6" fill="#080e20" stroke="currentColor" strokeWidth="2" />
      <circle cx="73" cy="35" r="6" fill="#080e20" stroke="currentColor" strokeWidth="2" />
    </svg>
  </div>;
}
