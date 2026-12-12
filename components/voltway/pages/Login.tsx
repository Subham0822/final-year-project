import React from 'react';
import { ArrowRight, LockKeyhole, Zap } from 'lucide-react';
import { LanguageSelect } from '../context/LocaleContext';

export function Login({ onSuccess }: { onSuccess: () => void }) {
  // Local presentation screen only. The backend has no user accounts or protected API.
  const [username, setUsername] = React.useState('');
  const [password, setPassword] = React.useState('');
  const [error, setError] = React.useState('');
  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (username.trim() === 'admin' && password === 'admin') {
      onSuccess();
    } else {
      setError('Incorrect username or password.');
    }
  };
  return <main className="vp-login-page">
    <div className="vp-login-language"><LanguageSelect /></div>
    <div className="vp-login-aurora" aria-hidden="true" />
    <section className="vp-login-card" aria-labelledby="vp-login-title">
      <div className="vp-login-logo"><Zap size={25} aria-hidden="true" /><span>VoltPath AI</span></div>
      <div className="vp-login-icon"><LockKeyhole size={26} aria-hidden="true" /></div>
      <h1 id="vp-login-title">Welcome back</h1>
      <p>Sign in to plan your EV trip.</p>
      <form onSubmit={submit}>
        <label htmlFor="vp-username">Username</label>
        <input id="vp-username" autoComplete="username" value={username} onChange={event => { setUsername(event.target.value); setError(''); }} required />
        <label htmlFor="vp-password">Password</label>
        <input id="vp-password" type="password" autoComplete="current-password" value={password} onChange={event => { setPassword(event.target.value); setError(''); }} required />
        {error && <p className="vp-login-error" role="alert">{error}</p>}
        <button className="vp-primary" type="submit">Sign in <ArrowRight size={18} aria-hidden="true" /></button>
      </form>
    </section>
  </main>;
}
