export const DEEP_CORRIDORS = [
  { id: 'bengaluru-bhubaneswar', label: 'Bengaluru → Bhubaneswar', origin: [12.9716, 77.5946], destination: [20.2961, 85.8245] },
  { id: 'bengaluru-chennai', label: 'Bengaluru → Chennai', origin: [12.9716, 77.5946], destination: [13.0827, 80.2707] },
  { id: 'bengaluru-coimbatore', label: 'Bengaluru → Coimbatore', origin: [12.9716, 77.5946], destination: [11.0168, 76.9558] },
  { id: 'chennai-madurai', label: 'Chennai → Madurai', origin: [13.0827, 80.2707], destination: [9.9252, 78.1198] },
  { id: 'kochi-bengaluru', label: 'Kochi → Bengaluru', origin: [9.9312, 76.2673], destination: [12.9716, 77.5946] },
  { id: 'bengaluru-mangaluru', label: 'Bengaluru → Mangaluru', origin: [12.9716, 77.5946], destination: [12.9141, 74.856] },
  { id: 'chennai-coimbatore', label: 'Chennai → Coimbatore', origin: [13.0827, 80.2707], destination: [11.0168, 76.9558] },
  { id: 'thiruvananthapuram-coimbatore', label: 'Thiruvananthapuram → Coimbatore', origin: [8.5241, 76.9366], destination: [11.0168, 76.9558] },
] as const;

export function deepCorridorFor(origin: {lat:number;lng:number}, destination: {lat:number;lng:number}) {
  return DEEP_CORRIDORS.find(item =>
    Math.abs(origin.lat - item.origin[0]) < .0001 && Math.abs(origin.lng - item.origin[1]) < .0001 &&
    Math.abs(destination.lat - item.destination[0]) < .0001 && Math.abs(destination.lng - item.destination[1]) < .0001);
}
