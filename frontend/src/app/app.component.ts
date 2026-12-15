import { CommonModule, isPlatformBrowser } from '@angular/common';
import { Component, OnInit, Inject, PLATFORM_ID, effect } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { DashboardComponent } from './dashboard/dashboard.component';
import { GlobalsService } from './globals.service';
import { HeaderComponent } from './header/header.component';
import { SidebarComponent } from './sidebar/sidebar.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, DashboardComponent, CommonModule, HeaderComponent, SidebarComponent],
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.css'],
})
export class AppComponent implements OnInit {
  AppName = 'BOATCO2';

  private map: any; // Leaflet map, dynamically imported (browser only)
  private leaflet: any;
  private routeLayer: any;

  constructor(
    public globals: GlobalsService,
    @Inject(PLATFORM_ID) private platformId: Object,
  ) {
    // Redraw the route whenever a new estimate arrives.
    effect(() => {
      const estimate = this.globals.estimate();
      if (estimate && this.map && this.leaflet) {
        this.drawRoute(estimate.route_geojson);
      }
    });
  }

  ngOnInit(): void {
    if (isPlatformBrowser(this.platformId)) {
      void this.initMap();
    }
  }

  private async initMap(): Promise<void> {
    this.leaflet = await import('leaflet');
    const L = this.leaflet;
    this.map = L.map('map', {
      center: [20, 0],
      zoom: 2,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '© OpenStreetMap contributors',
    }).addTo(this.map);

    const estimate = this.globals.estimate();
    if (estimate) {
      this.drawRoute(estimate.route_geojson);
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
