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
  { name: 'Udaipur', state: 'Rajasthan', lat: 24.5854, lng: 73.7125 },
  { name: 'Jodhpur', state: 'Rajasthan', lat: 26.2389, lng: 73.0243 },
  { name: 'Kota', state: 'Rajasthan', lat: 25.2138, lng: 75.8648 },
  { name: 'Ajmer', state: 'Rajasthan', lat: 26.4499, lng: 74.6399 },
  { name: 'Bikaner', state: 'Rajasthan', lat: 28.0229, lng: 73.3119 },
  { name: 'Alwar', state: 'Rajasthan', lat: 27.553, lng: 76.6346 },
  { name: 'Sikar', state: 'Rajasthan', lat: 27.6108, lng: 75.1406 },
  { name: 'Tonk', state: 'Rajasthan', lat: 26.1652, lng: 75.7885 },
  { name: 'Kanpur', state: 'Uttar Pradesh', lat: 26.4499, lng: 80.3319 },
  { name: 'Varanasi', state: 'Uttar Pradesh', lat: 25.3176, lng: 82.9739 },
  { name: 'Meerut', state: 'Uttar Pradesh', lat: 28.9845, lng: 77.7064 },
  { name: 'Ghaziabad', state: 'Uttar Pradesh', lat: 28.6692, lng: 77.4538 },
  { name: 'Noida', state: 'Uttar Pradesh', lat: 28.5355, lng: 77.391 },
  { name: 'Prayagraj', state: 'Uttar Pradesh', lat: 25.4358, lng: 81.8463 },
  { name: 'Gorakhpur', state: 'Uttar Pradesh', lat: 26.7606, lng: 83.3732 },
  { name: 'Bareilly', state: 'Uttar Pradesh', lat: 28.367, lng: 79.4304 },
  { name: 'Moradabad', state: 'Uttar Pradesh', lat: 28.8386, lng: 78.773 },
  { name: 'Saharanpur', state: 'Uttar Pradesh', lat: 29.964, lng: 77.546 },
  { name: 'Firozabad', state: 'Uttar Pradesh', lat: 27.1592, lng: 78.3957 },
  { name: 'Jhansi', state: 'Uttar Pradesh', lat: 25.4484, lng: 78.5685 },
  { name: 'Jabalpur', state: 'Madhya Pradesh', lat: 23.1815, lng: 79.9864 },
  { name: 'Gwalior', state: 'Madhya Pradesh', lat: 26.2183, lng: 78.1828 },
  { name: 'Ujjain', state: 'Madhya Pradesh', lat: 23.1765, lng: 75.7885 },
  { name: 'Sagar', state: 'Madhya Pradesh', lat: 23.8395, lng: 78.7468 },
  { name: 'Ratlam', state: 'Madhya Pradesh', lat: 23.3315, lng: 75.0383 },
  { name: 'Neemuch', state: 'Madhya Pradesh', lat: 24.4766, lng: 74.8691 },
  { name: 'Chhindwara', state: 'Madhya Pradesh', lat: 22.0556, lng: 78.9382 },
  { name: 'Vadodara', state: 'Gujarat', lat: 22.3072, lng: 73.1812 },
  { name: 'Rajkot', state: 'Gujarat', lat: 22.3039, lng: 70.8022 },
  { name: 'Bhavnagar', state: 'Gujarat', lat: 21.7645, lng: 72.1519 },
  { name: 'Jamnagar', state: 'Gujarat', lat: 22.4707, lng: 70.0577 },
  { name: 'Junagadh', state: 'Gujarat', lat: 21.52, lng: 70.4593 },
  { name: 'Gandhinagar', state: 'Gujarat', lat: 23.2156, lng: 72.6369 },
  { name: 'Anand', state: 'Gujarat', lat: 22.5555, lng: 72.9543 },
  { name: 'Bharuch', state: 'Gujarat', lat: 21.7058, lng: 72.9959 },
  { name: 'Nashik', state: 'Maharashtra', lat: 20.0094, lng: 73.791 },
  { name: 'Aurangabad', state: 'Maharashtra', lat: 19.8762, lng: 75.3433 },
  { name: 'Thane', state: 'Maharashtra', lat: 19.2183, lng: 72.9781 },
  { name: 'Navi Mumbai', state: 'Maharashtra', lat: 19.033, lng: 73.0297 },
  { name: 'Solapur', state: 'Maharashtra', lat: 17.6599, lng: 75.9064 },
  { name: 'Amravati', state: 'Maharashtra', lat: 20.9374, lng: 77.7796 },
  { name: 'Kolhapur', state: 'Maharashtra', lat: 16.705, lng: 74.2433 },
  { name: 'Sangli', state: 'Maharashtra', lat: 16.8524, lng: 74.5815 },
  { name: 'Akola', state: 'Maharashtra', lat: 20.7001, lng: 77.0082 },
  { name: 'Dhule', state: 'Maharashtra', lat: 20.9042, lng: 74.7746 },
  { name: 'Mangalore', state: 'Karnataka', lat: 12.9141, lng: 74.856 },
  { name: 'Hubli', state: 'Karnataka', lat: 15.3647, lng: 75.124 },
  { name: 'Belgaum', state: 'Karnataka', lat: 15.8497, lng: 74.4977 },
  { name: 'Gulbarga', state: 'Karnataka', lat: 17.3297, lng: 76.8344 },
  { name: 'Davanagere', state: 'Karnataka', lat: 14.4644, lng: 75.9218 },
  { name: 'Bellary', state: 'Karnataka', lat: 15.1394, lng: 76.9354 },
  { name: 'Shimoga', state: 'Karnataka', lat: 13.9299, lng: 75.5681 },
  { name: 'Tumkur', state: 'Karnataka', lat: 13.3409, lng: 77.1016 },
  { name: 'Raichur', state: 'Karnataka', lat: 16.2078, lng: 77.3555 },
  { name: 'Coimbatore', state: 'Tamil Nadu', lat: 11.0168, lng: 76.9558 },
  { name: 'Madurai', state: 'Tamil Nadu', lat: 9.9252, lng: 78.1198 },
  { name: 'Tiruchirappalli', state: 'Tamil Nadu', lat: 10.7905, lng: 78.7047 },
  { name: 'Salem', state: 'Tamil Nadu', lat: 11.6643, lng: 78.146 },
  { name: 'Tirunelveli', state: 'Tamil Nadu', lat: 8.7139, lng: 77.7567 },
  { name: 'Erode', state: 'Tamil Nadu', lat: 11.341, lng: 77.7178 },
  { name: 'Vellore', state: 'Tamil Nadu', lat: 12.9165, lng: 79.1325 },
  { name: 'Thoothukudi', state: 'Tamil Nadu', lat: 8.7642, lng: 78.1346 },
  { name: 'Dindigul', state: 'Tamil Nadu', lat: 10.3508, lng: 77.9804 },
  { name: 'Thanjavur', state: 'Tamil Nadu', lat: 10.787, lng: 79.1378 },
  { name: 'Kozhikode', state: 'Kerala', lat: 11.2588, lng: 75.7804 },
  { name: 'Thrissur', state: 'Kerala', lat: 10.5276, lng: 76.2144 },
  { name: 'Kollam', state: 'Kerala', lat: 8.8932, lng: 76.6147 },
  { name: 'Alappuzha', state: 'Kerala', lat: 9.4981, lng: 76.3388 },
  { name: 'Palakkad', state: 'Kerala', lat: 10.7811, lng: 76.6548 },
  { name: 'Malappuram', state: 'Kerala', lat: 11.0576, lng: 76.0721 },
  { name: 'Kannur', state: 'Kerala', lat: 11.8745, lng: 75.3704 },
  { name: 'Vijayawada', state: 'Andhra Pradesh', lat: 16.5062, lng: 80.648 },
  { name: 'Guntur', state: 'Andhra Pradesh', lat: 16.3067, lng: 80.4365 },
  { name: 'Nellore', state: 'Andhra Pradesh', lat: 14.4426, lng: 79.9865 },
  { name: 'Kurnool', state: 'Andhra Pradesh', lat: 15.8281, lng: 78.0373 },
  { name: 'Tirupati', state: 'Andhra Pradesh', lat: 13.6288, lng: 79.4192 },
  { name: 'Rajahmundry', state: 'Andhra Pradesh', lat: 17.0005, lng: 81.804 },
  { name: 'Warangal', state: 'Telangana', lat: 17.9689, lng: 79.5941 },
  { name: 'Nizamabad', state: 'Telangana', lat: 18.6723, lng: 78.0968 },
  { name: 'Khammam', state: 'Telangana', lat: 17.2476, lng: 80.1502 },
  { name: 'Karimnagar', state: 'Telangana', lat: 18.4389, lng: 79.1278 },
  { name: 'Ramagundam', state: 'Telangana', lat: 18.8, lng: 79.455 },
  { name: 'Cuttack', state: 'Odisha', lat: 20.4625, lng: 85.883 },
  { name: 'Rourkela', state: 'Odisha', lat: 22.2604, lng: 84.8536 },
  { name: 'Berhampur', state: 'Odisha', lat: 19.3205, lng: 84.7888 },
  { name: 'Sambalpur', state: 'Odisha', lat: 21.47, lng: 83.9734 },
  { name: 'Balasore', state: 'Odisha', lat: 21.4896, lng: 86.9234 },
  { name: 'Asansol', state: 'West Bengal', lat: 23.6739, lng: 86.9524 },
  { name: 'Siliguri', state: 'West Bengal', lat: 26.718, lng: 88.4242 },
  { name: 'Durgapur', state: 'West Bengal', lat: 23.4842, lng: 87.3102 },
  { name: 'Bardhaman', state: 'West Bengal', lat: 23.2445, lng: 87.8677 },
  { name: 'Hooghly', state: 'West Bengal', lat: 22.9048, lng: 88.3967 },
  { name: 'Gaya', state: 'Bihar', lat: 24.7957, lng: 85.008 },
  { name: 'Bhagalpur', state: 'Bihar', lat: 25.2489, lng: 87.0056 },
  { name: 'Muzaffarpur', state: 'Bihar', lat: 26.1218, lng: 85.3877 },
  { name: 'Darbhanga', state: 'Bihar', lat: 26.1542, lng: 85.8971 },
  { name: 'Purnia', state: 'Bihar', lat: 25.7794, lng: 87.4788 },
  { name: 'Arrah', state: 'Bihar', lat: 25.5604, lng: 84.6602 },
  { name: 'Dhanbad', state: 'Jharkhand', lat: 23.7957, lng: 86.4304 },
  { name: 'Bokaro', state: 'Jharkhand', lat: 23.6693, lng: 86.1511 },
  { name: 'Deoghar', state: 'Jharkhand', lat: 24.4839, lng: 86.6952 },
  { name: 'Hazaribagh', state: 'Jharkhand', lat: 23.992, lng: 85.3698 },
  { name: 'Giridih', state: 'Jharkhand', lat: 24.1889, lng: 86.3136 },
  { name: 'Silchar', state: 'Assam', lat: 24.8337, lng: 92.7898 },
  { name: 'Dibrugarh', state: 'Assam', lat: 27.4728, lng: 94.912 },
  { name: 'Jorhat', state: 'Assam', lat: 26.7505, lng: 94.2051 },
  { name: 'Nagaon', state: 'Assam', lat: 26.3565, lng: 92.688 },
  { name: 'Tinsukia', state: 'Assam', lat: 27.489, lng: 95.4012 },
  { name: 'Shillong', state: 'Meghalaya', lat: 25.5788, lng: 91.8933 },
  { name: 'Imphal', state: 'Manipur', lat: 24.817, lng: 93.9368 },
  { name: 'Kohima', state: 'Nagaland', lat: 25.6751, lng: 94.1086 },
  { name: 'Aizawl', state: 'Mizoram', lat: 23.7365, lng: 92.7174 },
  { name: 'Agartala', state: 'Tripura', lat: 23.8315, lng: 91.2868 },
  { name: 'Ludhiana', state: 'Punjab', lat: 30.901, lng: 75.8573 },
  { name: 'Amritsar', state: 'Punjab', lat: 31.634, lng: 74.8723 },
  { name: 'Jalandhar', state: 'Punjab', lat: 31.326, lng: 75.5762 },
  { name: 'Patiala', state: 'Punjab', lat: 30.3398, lng: 76.3869 },
  { name: 'Bathinda', state: 'Punjab', lat: 30.211, lng: 74.9455 },
  { name: 'Pathankot', state: 'Punjab', lat: 32.2744, lng: 75.6524 },
  { name: 'Faridabad', state: 'Haryana', lat: 28.4089, lng: 77.3178 },
  { name: 'Gurugram', state: 'Haryana', lat: 28.4595, lng: 77.0266 },
  { name: 'Panipat', state: 'Haryana', lat: 29.3885, lng: 76.971 },
  { name: 'Rohtak', state: 'Haryana', lat: 28.8955, lng: 76.5806 },
  { name: 'Hisar', state: 'Haryana', lat: 29.1487, lng: 75.7217 },
  { name: 'Karnal', state: 'Haryana', lat: 29.6857, lng: 76.99 },
  { name: 'Yamunanagar', state: 'Haryana', lat: 30.1275, lng: 77.2833 },
  { name: 'Dharamshala', state: 'Himachal Pradesh', lat: 32.219, lng: 76.3234 },
  { name: 'Manali', state: 'Himachal Pradesh', lat: 32.2396, lng: 77.1889 },
  { name: 'Solan', state: 'Himachal Pradesh', lat: 30.9045, lng: 77.1008 },
  { name: 'Mandi', state: 'Himachal Pradesh', lat: 31.7034, lng: 76.9318 },
  { name: 'Haridwar', state: 'Uttarakhand', lat: 29.9457, lng: 78.1642 },
  { name: 'Rishikesh', state: 'Uttarakhand', lat: 30.0869, lng: 78.2676 },
  { name: 'Haldwani', state: 'Uttarakhand', lat: 29.2221, lng: 79.5135 },
  { name: 'Rudrapur', state: 'Uttarakhand', lat: 28.9815, lng: 79.4224 },
  { name: 'Jammu', state: 'Jammu and Kashmir', lat: 32.7266, lng: 74.857 },
  { name: 'Anantnag', state: 'Jammu and Kashmir', lat: 33.7321, lng: 75.1516 },
  { name: 'Baramulla', state: 'Jammu and Kashmir', lat: 34.198, lng: 74.3481 },
] as const satisfies readonly IndiaCity[];

export type CityLabel = (typeof INDIAN_CITIES)[number]['name'];

/** Legacy UI / session storage labels mapped to registry names. */
export const CITY_ALIASES: Record<string, CityLabel> = {
  Bangalore: 'Bengaluru',
  Gurgaon: 'Gurugram',
  Bombay: 'Mumbai',
  Calcutta: 'Kolkata',
  Madras: 'Chennai',
  Allahabad: 'Prayagraj',
  Trivandrum: 'Thiruvananthapuram',
  Cochin: 'Kochi',
  Poona: 'Pune',
  Baroda: 'Vadodara',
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