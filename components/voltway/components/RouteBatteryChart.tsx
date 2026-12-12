import React, { useId, useRef, useState, useEffect } from 'react';
import type { Route } from '../types';
import { batteryPoints, known, number } from '../lib/resultPresentation';
import { useLocale } from '../context/LocaleContext';
import { translateUiText } from '../lib/translations';
export function RouteBatteryChart({ route }: {
    route: Route;
}) {
    const { locale } = useLocale();
    const chartRef = useRef<SVGSVGElement>(null);
    const [width, setWidth] = useState(600);
    useEffect(() => { const el = chartRef.current; if (!el)
        return; const observer = new ResizeObserver(() => setWidth(el.getBoundingClientRect().width)); observer.observe(el); return () => observer.disconnect(); }, []);
    const id = useId();
    const points = batteryPoints(route);
    const reserve = route.plan?.reserveSoc;
    const x = (i: number) => 48 + i * (width - 80) / Math.max(1, points.length - 1), y = (v: number) => 190 - v * 1.6;
    const alt = points.filter(p => known(p.value)).map(p => `${translateUiText(locale, p.label)}: ${number(p.value)}%`).join('; ') + (known(reserve) ? `; ${translateUiText(locale, 'Reserve (your setting)')}: ${number(reserve)}%.` : '');
    return <section className="vo-battery" aria-labelledby={id}><h2 id={id}>Battery along the route</h2>
 <p className="vo-caption">Known points in journey order; spacing does not represent distance. Lines connect reported points, not estimates between them.</p>
 <svg ref={chartRef} viewBox={`0 0 ${width} 230`} role="img" aria-label={alt || 'No battery values returned.'}>
 {[0, 50, 100].map(v => <g key={v}><line x1="48" x2={width - 32} y1={y(v)} y2={y(v)} stroke="#DCE3DF"/><text x="4" y={y(v) + 4}>{v}%</text></g>)}
 {known(reserve) && <line x1="48" x2={width - 32} y1={y(reserve)} y2={y(reserve)} stroke="#4B5A58" strokeDasharray="5 5"/>}
 {points.map((p, i) => known(p.value) ? <g key={p.label}>
 {i > 0 && known(points[i - 1].value) && <line className="vo-battery-segment" pathLength="1" x1={x(i - 1)} y1={y(points[i - 1].value!)} x2={x(i)} y2={y(p.value)} stroke="#0F766E" strokeWidth="2"/>}
 <circle cx={x(i)} cy={y(p.value)} r="4" fill="#0F766E"><title>{translateUiText(locale, p.label)}: {number(p.value)}%</title></circle>
 <text x={x(i)} y="216" textAnchor="middle">{i === 0 ? 'Start' : i === points.length - 1 ? 'End' : `${Math.ceil(i / 2)}${i % 2 ? 'A' : 'D'}`}</text>
 </g> : null)}
 </svg>
 <details className="vo-chart-data"><summary>Battery values and reserve</summary><dl>{points.filter(p => known(p.value)).map(p => <div key={p.label}><dt>{translateUiText(locale, p.label)}</dt><dd>{number(p.value)}%</dd></div>)}{known(reserve) && <div><dt>Reserve (your setting)</dt><dd>{number(reserve)}%</dd></div>}</dl></details>
 </section>;
}
