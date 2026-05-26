import { GeocodedLocation } from '../types';

/** Local India city registry — coordinates for city centers (WGS84). */
export interface IndiaCity {
  name: string;
  state: string;
  lat: number;
  lng: number;
}

export const INDIAN_CITIES = [
  { name: 'Ahmedabad', state: 'Gujarat', lat: 23.0225, lng: 72.5714 },
  { name: 'Bengaluru', state: 'Karnataka', lat: 12.9716, lng: 77.5946 },
  { name: 'Bhopal', state: 'Madhya Pradesh', lat: 23.2599, lng: 77.4126 },
  { name: 'Bhubaneswar', state: 'Odisha', lat: 20.2961, lng: 85.8245 },
  { name: 'Chandigarh', state: 'Chandigarh', lat: 30.7333, lng: 76.7794 },
  { name: 'Chennai', state: 'Tamil Nadu', lat: 13.0827, lng: 80.2707 },
  { name: 'Dehradun', state: 'Uttarakhand', lat: 30.3165, lng: 78.0322 },
  { name: 'Delhi', state: 'Delhi', lat: 28.6139, lng: 77.209 },
  { name: 'Guwahati', state: 'Assam', lat: 26.1445, lng: 91.7362 },
  { name: 'Hyderabad', state: 'Telangana', lat: 17.385, lng: 78.4867 },
  { name: 'Indore', state: 'Madhya Pradesh', lat: 22.7196, lng: 75.8577 },
  { name: 'Jaipur', state: 'Rajasthan', lat: 26.9124, lng: 75.7873 },
  { name: 'Kochi', state: 'Kerala', lat: 9.9312, lng: 76.2673 },
  { name: 'Kolkata', state: 'West Bengal', lat: 22.5726, lng: 88.3639 },
  { name: 'Lucknow', state: 'Uttar Pradesh', lat: 26.8467, lng: 80.9462 },
  { name: 'Mumbai', state: 'Maharashtra', lat: 19.076, lng: 72.8777 },
  { name: 'Mysore', state: 'Karnataka', lat: 12.2958, lng: 76.6394 },
  { name: 'Nagpur', state: 'Maharashtra', lat: 21.1458, lng: 79.0882 },
  { name: 'Patna', state: 'Bihar', lat: 25.5941, lng: 85.1376 },
  { name: 'Pune', state: 'Maharashtra', lat: 18.5204, lng: 73.8567 },
  { name: 'Ranchi', state: 'Jharkhand', lat: 23.3441, lng: 85.3096 },
  { name: 'Shimla', state: 'Himachal Pradesh', lat: 31.1048, lng: 77.1734 },
  { name: 'Srinagar', state: 'Jammu and Kashmir', lat: 34.0837, lng: 74.7973 },
  { name: 'Surat', state: 'Gujarat', lat: 21.1702, lng: 72.8311 },
  { name: 'Thiruvananthapuram', state: 'Kerala', lat: 8.5241, lng: 76.9366 },
  { name: 'Visakhapatnam', state: 'Andhra Pradesh', lat: 17.6868, lng: 83.2185 },
  // Additional corridor / tourist nodes (existing product coverage)
  { name: 'Agra', state: 'Uttar Pradesh', lat: 27.1767, lng: 78.0081 },
] as const satisfies readonly IndiaCity[];

export type CityLabel = (typeof INDIAN_CITIES)[number]['name'];

/** Legacy UI / session storage labels mapped to registry names. */
const CITY_ALIASES: Record<string, CityLabel> = {
  Bangalore: 'Bengaluru',
};

export const CITY_LABELS: CityLabel[] = INDIAN_CITIES.map((city) => city.name);

export const LOCATION_MAPPING: Record<CityLabel, { lat: number; lng: number }> =
  Object.fromEntries(
    INDIAN_CITIES.map((city) => [city.name, { lat: city.lat, lng: city.lng }])
  ) as Record<CityLabel, { lat: number; lng: number }>;

export const DEFAULT_ORIGIN: CityLabel = 'Delhi';
export const DEFAULT_DESTINATION: CityLabel = 'Jaipur';

export function resolveCityName(label: string): CityLabel | null {
  if ((CITY_LABELS as readonly string[]).includes(label)) {
    return label as CityLabel;
  }
  const alias = CITY_ALIASES[label];
  return alias ?? null;
}

export function isCityLabel(label: string): label is CityLabel {
  return resolveCityName(label) !== null;
}

export function getCityByName(name: CityLabel): IndiaCity {
  return INDIAN_CITIES.find((city) => city.name === name)!;
}

export function getGeocodedLocation(label: string): GeocodedLocation | null {
  const name = resolveCityName(label);
  if (!name) return null;
  const city = getCityByName(name);
  return { lat: city.lat, lng: city.lng, label: city.name };
}

export function pickAlternateDestination(origin: CityLabel): CityLabel {
  return CITY_LABELS.find((name) => name !== origin) ?? DEFAULT_DESTINATION;
}

export function normalizeCityPair(
  origin: string,
  destination: string
): { origin: CityLabel; destination: CityLabel } {
  const safeOrigin = resolveCityName(origin) ?? DEFAULT_ORIGIN;
  let safeDestination = resolveCityName(destination) ?? DEFAULT_DESTINATION;
  if (safeDestination === safeOrigin) {
    safeDestination = pickAlternateDestination(safeOrigin);
  }
  return { origin: safeOrigin, destination: safeDestination };
}
