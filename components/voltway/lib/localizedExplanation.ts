import type { RouteExplanation } from '../types';
import type { Locale } from '../context/LocaleContext';

const metrics: Record<string, [string, string]> = {
  total_minutes: ['कुल यात्रा समय', 'মোট যাত্রার সময়'],
  drive_minutes: ['ड्राइव समय', 'চালনার সময়'],
  energy_kwh: ['ड्राइव में ऊर्जा उपयोग', 'চালনার শক্তি ব্যবহার'],
  wait_minutes: ['चार्जिंग प्रतीक्षा', 'চার্জিংয়ের অপেক্ষা'],
  charging_cost_inr: ['चार्जिंग लागत', 'চার্জিং খরচ'],
  distance_km: ['दूरी', 'দূরত্ব'],
  stop_count: ['चार्जिंग स्टॉप', 'চার্জিং স্টপ'],
};

export function localizedExplanation(explanation: RouteExplanation, locale: Locale, routeCount: number): string {
  if (locale === 'en') return explanation.summary;
  const hindi = locale === 'hi';
  const claims = explanation.comparisons?.filter(claim => metrics[claim.metric] && claim.route_rank > 1) ?? [];
  const intro = hindi ? 'योजनाकार ने मार्ग 1 को पहले स्थान पर रखा।' : 'পরিকল্পনাকারী রুট ১-কে প্রথম স্থানে রেখেছে।';
  if (!claims.length) return `${intro} ${routeCount === 1
    ? (hindi ? 'इस खोज में तुलना के लिए कोई दूसरा संभव मार्ग नहीं मिला।' : 'এই খোঁজে তুলনা করার মতো অন্য কোনো সম্ভাব্য রুট পাওয়া যায়নি।')
    : (hindi ? 'लौटे हुए मार्ग अनुमानों में कोई सत्यापित संख्यात्मक अंतर नहीं दिखता।' : 'ফিরে আসা রুটের অনুমানগুলিতে কোনো যাচাই করা সংখ্যাগত পার্থক্য দেখা যাচ্ছে না।')}`;
  return [intro, ...claims.map(claim => {
    const metric = metrics[claim.metric][hindi ? 0 : 1];
    const other = hindi ? `मार्ग ${claim.route_rank}` : `রুট ${claim.route_rank}`;
    if (claim.relation === 'lower') return hindi
      ? `मार्ग 1 में ${other} की तुलना में ${metric} कम है।`
      : `রুট ১-এ ${other}-এর তুলনায় ${metric} কম।`;
    return hindi
      ? `समझौता: ${other} में मार्ग 1 की तुलना में ${metric} कम है।`
      : `বিকল্পের সুবিধা: ${other}-এ রুট ১-এর তুলনায় ${metric} কম।`;
  })].join(' ');
}
