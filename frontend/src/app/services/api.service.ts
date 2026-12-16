import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../environments/environment';

export interface Ship {
  imo: string;
  name: string;
  ship_type: string;
  fuel_kg_per_nm: number;
  co2_kg_per_nm: number;
}

export interface Port {
  port: string;
  country: string;
  locode: string;
  lat: number;
  lon: number;
  /** River/lake (inland) port, reached via an inland waterway leg. */
  inland?: boolean;
  /** False when no navigable inland graph covers this port yet. */
  inland_supported?: boolean;
}

export interface VoyageEstimate {
  ship: Ship;
  origin: { port: string; country?: string; lat: number; lon: number };
  destination: { port: string; country?: string; lat: number; lon: number };
  route_geojson: {
    type: string;
    geometry: { type: string; coordinates: [number, number][] };
    properties?: {
      length?: number;
      units?: string;
      /** True when the route includes an inland-waterway leg. */
      inland_leg?: boolean;
      /** Named canal/strait corridors the schematic route passes through. */
      corridors_applied?: string[];
      [key: string]: unknown;
    };
  };
  distance_nm: number;
  fuel_kg: number;
  fuel_tonnes: number;
  co2_kg: number;
  co2_tonnes: number;
  co2_tonnes_low: number;
  co2_tonnes_high: number;
  method: string;
  data_vintage: string;
  /** Inland-waterway / ship-access caveats for this route, if any. */
  routing_notes?: string[];
}

@Injectable({
  providedIn: 'root',
})
export class ApiService {
  private apiUrl = environment.apiBaseUrl;

  constructor(private http: HttpClient) {}

  /** Search ships server-side instead of downloading the full ship list. */
  searchBoats(query: string): Observable<Ship[]> {
    return this.http.get<Ship[]>(`${this.apiUrl}/search_boats`, {
      params: { q: query, limit: 20 },
    });
  }

  getPorts(): Observable<Port[]> {
    return this.http.get<Port[]>(`${this.apiUrl}/get_ports`);
  }

  estimateVoyage(ship: Ship, origin: Port, destination: Port): Observable<VoyageEstimate> {
    return this.http.post<VoyageEstimate>(`${this.apiUrl}/estimate_voyage`, {
      imo: ship.imo,
      origin: { port: origin.port, country: origin.country, lat: origin.lat, lon: origin.lon },
      destination: {
        port: destination.port,
        country: destination.country,
        lat: destination.lat,
        lon: destination.lon,
      },
    });
  }
}
