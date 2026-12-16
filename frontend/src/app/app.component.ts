import { CommonModule } from '@angular/common';
import { Component, afterNextRender, effect, signal } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { DashboardComponent } from './dashboard/dashboard.component';
import { GlobalsService } from './globals.service';
import { HeaderComponent } from './header/header.component';
import { PagesComponent } from './pages/pages.component';
import { SidebarComponent } from './sidebar/sidebar.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, DashboardComponent, CommonModule, HeaderComponent, SidebarComponent, PagesComponent],
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.css'],
})
export class AppComponent {
  AppName = 'BOATCO2';

  /** Shown under the map only if Leaflet itself fails to load/initialise. */
  mapError = signal<string | null>(null);

  private map: any; // Leaflet map, dynamically imported (browser only)
  private leaflet: any;
  private routeLayer: any;

  constructor(public globals: GlobalsService) {
    // Redraw the route whenever a new estimate arrives.
    effect(() => {
      const estimate = this.globals.estimate();
      if (estimate && this.map && this.leaflet) {
        this.drawRoute(estimate.route_geojson);
      }
    });

    // Leaflet needs a re-measure after being hidden on other pages.
    effect(() => {
      if (this.globals.view() === 'dashboard' && this.map) {
        requestAnimationFrame(() => this.map?.invalidateSize());
      }
    });

    // afterNextRender only runs in the browser, once the #map element is
    // laid out, so Leaflet measures the container correctly (and the
    // server-prerendered page never tries to initialise a map).
    afterNextRender(() => {
      void this.initMap();
    });
  }

  private async initMap(): Promise<void> {
    try {
      const leafletModule: any = await import('leaflet');
      // Leaflet is a CommonJS/UMD package: the production bundle exposes it
      // as the lazy chunk's default export only, so `leafletModule.map` is
      // undefined and the map silently never initialised (blank panel, no
      // zoom controls or attribution). Unwrap the default export.
      this.leaflet = leafletModule.default ?? leafletModule;
      const L = this.leaflet;
      this.map = L.map('map', {
        center: [20, 0],
        zoom: 2,
      });

      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 18,
        attribution: '© OpenStreetMap contributors',
      }).addTo(this.map);

      // Re-measure once hydration/layout has settled, in case the
      // container size changed after initialisation.
      requestAnimationFrame(() => this.map?.invalidateSize());

      const estimate = this.globals.estimate();
      if (estimate) {
        this.drawRoute(estimate.route_geojson);
      }
    } catch {
      this.mapError.set(
        'The map could not be loaded. You can still run an estimate — the result will appear above.',
      );
    }
  }

  private drawRoute(routeGeojson: {
    geometry: { coordinates: [number, number][] };
  }): void {
    const L = this.leaflet;
    if (this.routeLayer) {
      this.routeLayer.remove();
    }
    // GeoJSON coordinates are [longitude, latitude]; Leaflet wants [lat, lon].
    const latLngs = routeGeojson.geometry.coordinates.map(
      ([lon, lat]) => [lat, lon] as [number, number],
    );
    this.routeLayer = L.layerGroup([
      L.polyline(latLngs, { color: '#0b6e4f', weight: 3 }),
      L.circleMarker(latLngs[0], { radius: 6, color: '#0b6e4f' }),
      L.circleMarker(latLngs[latLngs.length - 1], { radius: 6, color: '#b3001b' }),
    ]).addTo(this.map);
    this.map.fitBounds(L.latLngBounds(latLngs), { padding: [30, 30] });
  }
}
