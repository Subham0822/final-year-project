import React from 'react';
import { NavLink } from 'react-router-dom';
import { Navigation, Map, BarChart3, Zap, ClipboardList } from 'lucide-react';
export const Sidebar=()=> <aside className="vp-sidebar"><div className="vp-brand"><Zap size={24}/><div><h2>VoltPath AI</h2><span>EV trip planner · India</span></div></div><nav aria-label="Main navigation">{[{to:'/',label:'Trip Planner',Icon:Navigation},{to:'/results',label:'Route Options',Icon:Map},{to:'/outcomes',label:'Trip Outcomes',Icon:ClipboardList},{to:'/analysis',label:'Trip Insights',Icon:BarChart3}].map(({to,label,Icon})=><NavLink end={to==='/'} key={to} to={to} className={({isActive})=>isActive?'active':''}><Icon size={18}/>{label}</NavLink>)}</nav></aside>;
