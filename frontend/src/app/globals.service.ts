import { Injectable, signal } from '@angular/core';

import { Port, Ship, VoyageEstimate } from './services/api.service';

export type PageView = 'dashboard' | 'calculator' | 'project' | 'about';

/**
 * Shared application state. The sidebar writes selections here, the app
 * component draws the route on the map, and the dashboard shows the result.
 */
@Injectable({
  providedIn: 'root',
})
export class GlobalsService {
  AppName = 'BOATCO2';

  /** Which page the nav shows. Dashboard is the calculator + map. */
  view = signal<PageView>('dashboard');

  shipsData = signal<Ship[]>([]);
  portsData = signal<Port[]>([]);

  selectedShip = signal<Ship | null>(null);
  originPort = signal<Port | null>(null);
  destinationPort = signal<Port | null>(null);

  estimate = signal<VoyageEstimate | null>(null);
  estimating = signal(false);
  estimateError = signal<string | null>(null);
}
