import { Route } from "../types";

export interface RouteInsight {
  type: "efficiency" | "tradeoff" | "risk" | "optimization";
  title: string;
  description: string;
  severity: "low" | "medium" | "high";
}

export interface RouteAnalysis {
  efficiencyScore: number;
  confidenceScore: number;
  confidenceReason: string;
  riskLevel: "Low" | "Medium" | "High";
  chargingDependency: number; // 0-100
  timeCostTradeoff: string;
  summary: string;
  insights: RouteInsight[];
}

export function analyzeRoutes(selectedRoute: Route, allRoutes: Route[]): RouteAnalysis {
  const insights: RouteInsight[] = [];

  const parseTime = (timeStr: string): number => {
    const hoursMatch = timeStr.match(/(\d+)h/);
    const minsMatch = timeStr.match(/(\d+)m/);
    let total = 0;
    if (hoursMatch) total += parseInt(hoursMatch[1]) * 60;
    if (minsMatch) total += parseInt(minsMatch[1]);
    return total;
  };

  const parseCost = (costStr: string): number => {
    const parsed = parseFloat(costStr.replace(/[^0-9.]/g, ""));
    return Number.isNaN(parsed) ? 0 : parsed;
  };

  const selectedTime = parseTime(selectedRoute.time);
  const selectedCost = parseCost(selectedRoute.cost);

  // 1. Efficiency Score Calculation
  const times = allRoutes.map(r => parseTime(r.time));
  const costs = allRoutes.map(r => parseCost(r.cost));
  
  const fastestTime = Math.min(...times);
  const cheapestCost = Math.min(...costs);
  const slowestTime = Math.max(...times);
  const maxCost = Math.max(...costs);
  
  // Weights: 60% time, 40% cost for general score
  const timeEfficiency = (fastestTime / selectedTime);
  const costEfficiency = selectedCost === 0 ? 1 : cheapestCost / selectedCost;
  const efficiencyScore = Math.round((timeEfficiency * 60 + costEfficiency * 40));

  // 2. Risk Level & Low SOC
  let currentRisk: "Low" | "Medium" | "High" = "Low";
  const lowSOCThreshold = 18;
  const risks: string[] = [];
  let lowestArrivalSOC = 100;
  
  for (const stop of selectedRoute.chargingStops) {
    const soc = parseInt(stop.SoCAtArrival || "100");
    if (soc < lowestArrivalSOC) lowestArrivalSOC = soc;
    
    if (soc < 12) {
      currentRisk = "High";
    } else if (soc < lowSOCThreshold) {
      if ((currentRisk as string) !== "High") {
        currentRisk = "Medium";
      }
    }
    
    if (soc < lowSOCThreshold) {
      risks.push(`${stop.name} (${soc}%)`);
    }
  }

  // 2.1 Confidence Score Calculation
  let confidence = 100;
  let confidenceReasons: string[] = [];
  const distNumber = parseFloat(selectedRoute.distance.replace(/[^0-9.]/g, "")) || 400;

  // SOC Penalty
  if (lowestArrivalSOC < 25) {
    const penalty = Math.min(40, (25 - lowestArrivalSOC) * 2.5);
    confidence -= penalty;
    confidenceReasons.push(`Tight SoC margin (${lowestArrivalSOC}%)`);
  } else {
    confidenceReasons.push("Healthy energy reserves");
  }

  // Stops Penalty
  if (selectedRoute.chargingStops.length > 2) {
    const penalty = (selectedRoute.chargingStops.length - 2) * 5;
    confidence -= penalty;
    confidenceReasons.push("Multiple intercept dependencies");
  } else if (selectedRoute.chargingStops.length === 0) {
    confidenceReasons.push("Direct trajectory");
  }

  // Complexity (Distance)
  if (distNumber > 600) {
    confidence -= 10;
    confidenceReasons.push("Long-range complexity");
  }

  // Reliability (Mock factor based on speed)
  const isOptimalSpeed = selectedRoute.chargingStops.every(s => s.speedKW >= 150);
  if (!isOptimalSpeed) {
    confidence -= 5;
    confidenceReasons.push("Lower node performance");
  } else if (selectedRoute.chargingStops.length > 0) {
    confidenceReasons.push("High-power infrastructure");
  }

  const confidenceScore = Math.max(10, Math.round(confidence));
  const confidenceReason = confidenceReasons.join(" • ");

  if (risks.length > 0) {
    insights.push({
      type: "risk",
      title: "Lowest SoC: " + lowestArrivalSOC + "%",
      description: `Battery drops to ${lowestArrivalSOC}% at ${risks[0].split(' ')[0]}. This is ${lowestArrivalSOC < 15 ? 'near critical' : 'within manageable'} limits but requires adherence to efficiency speeds.`,
      severity: (currentRisk as string) === "High" ? "high" : "medium"
    });
  } else if (lowestArrivalSOC !== 100) {
    insights.push({
      type: "efficiency",
      title: "Safe Range Margin",
      description: `The lowest battery state during this journey is ${lowestArrivalSOC}%, providing a healthy buffer above the 15% recommended safety threshold.`,
      severity: "low"
    });
  }

  // 3. Charging Dependency
  const totalStops = selectedRoute.chargingStops.length;
  // High dependency if many stops relative to distance
  const chargingDependency = Math.min(100, Math.round((totalStops * 200) / (distNumber / 100)));

  // 4. Time vs Cost Tradeoff Summary
  let tradeoffSummary = "";
  const timePenalty = selectedTime - fastestTime;
  const costPenalty = selectedCost - cheapestCost;
  const costSaving = maxCost - selectedCost;

  if (selectedTime === fastestTime && selectedCost === cheapestCost) {
    tradeoffSummary = "Dominant trajectory: Best in class for both speed and economy.";
  } else if (selectedTime === fastestTime) {
    tradeoffSummary = `Speed-prioritized: Arrives ${slowestTime - selectedTime}m faster than economy options, but costs $${costPenalty.toFixed(2)} more.`;
  } else if (selectedCost === cheapestCost) {
    tradeoffSummary = `Economy-prioritized: Saves $${costSaving.toFixed(2)} in energy costs, adding ${timePenalty}m to total travel time.`;
  } else {
    tradeoffSummary = "Balanced approach: Optimized for a mix of transit speed and energy expenditure.";
  }

  // Summarization (AI-style)
  let summary = "";
  if (selectedTime === fastestTime) {
    summary = `This route reduces transit time by ${slowestTime - selectedTime} minutes compared to alternative paths, utilizing high-power charging nodes to maximize throughput.`;
  } else if (selectedCost === cheapestCost) {
    summary = `This is your most economical trajectory, saving $${costSaving.toFixed(2)} in charging fees while maintaining a predictable ${selectedRoute.time} arrival window.`;
  } else {
    const timeRef = selectedTime - fastestTime;
    summary = `A balanced trajectory that provides a ${lowestArrivalSOC}% battery buffer while remaining only ${timeRef} minutes behind the absolute fastest path.`;
  }

  if ((currentRisk as string) === "High") {
    summary += ` Caution: Minimum SOC reaches ${lowestArrivalSOC}%. Any unforeseen traffic could require an emergency range extension.`;
  }

  // Nuanced explanations
  if (totalStops === 0 && distNumber > 300) {
     insights.push({
        type: "efficiency",
        title: "Direct Transit",
        description: "Zero charging stops required. Maximizes point-to-point velocity using full battery potential.",
        severity: "low"
     });
  } else if (totalStops > 0) {
     const avgDuration = Math.round(selectedRoute.chargingStops.reduce((a, b) => a + parseInt(b.stopDuration || "0", 10), 0) / totalStops);
     insights.push({
        type: "optimization",
        title: "Fast-Charge Intervals",
        description: `Average charging duration of ${avgDuration}m per stop keeps the battery in the optimal 20-80% fast-charging zone.`,
        severity: "low"
     });
  }

  return {
    efficiencyScore,
    confidenceScore,
    confidenceReason,
    riskLevel: currentRisk,
    chargingDependency,
    timeCostTradeoff: tradeoffSummary,
    summary,
    insights
  };
}
