
import { Component, afterNextRender, effect, signal, ChangeDetectionStrategy } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { DashboardComponent } from './dashboard/dashboard.component';
import { environment } from '../environments/environment';
import { GlobalsService } from './globals.service';
import { HeaderComponent } from './header/header.component';
import { PagesComponent } from './pages/pages.component';
import { VoyageEstimate } from './services/api.service';
import { SidebarComponent } from './sidebar/sidebar.component';
import { ThemeService } from './theme.service';

type LatLng = [number, number];

/** Gradient stops for the route line, origin (teal) to destination (pink). */
const ROUTE_STOPS: [number, [number, number, number]][] = [
  [0, [14, 149, 148]],
  [0.45, [47, 107, 255]],
  [0.75, [123, 47, 247]],
  [1, [232, 62, 140]],
];

function routeColor(fraction: number): string {
  const f = Math.min(1, Math.max(0, fraction));
  for (let i = 1; i < ROUTE_STOPS.length; i++) {
    const [endAt, end] = ROUTE_STOPS[i];
    if (f <= endAt) {
      const [startAt, start] = ROUTE_STOPS[i - 1];
      const t = endAt === startAt ? 0 : (f - startAt) / (endAt - startAt);
      const rgb = start.map((v, c) => Math.round(v + (end[c] - v) * t));
      return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`;
    }
  }
  const [, last] = ROUTE_STOPS[ROUTE_STOPS.length - 1];
  return `rgb(${last[0]}, ${last[1]}, ${last[2]})`;
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  );
}

const SHIP_SVG =
  '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">' +
  '<path d="M20 21c-1.39 0-2.78-.47-4-1.35C14.78 20.53 13.39 21 12 21s-2.78-.47-4-1.35C6.78 20.53 5.39 21 4 21H2v-2h2c1.38 0 2.74-.35 4-.99V9c0-1.1.9-2 2-2h1V5c0-.55.45-1 1-1s1 .45 1 1v2h1c1.1 0 2 .9 2 2v9.01c1.26.64 2.62.99 4 .99h2v2h-2zM6 13l1.5 2h9L18 13H6z"/></svg>';

@Component({
    selector: 'app-root',
    imports: [RouterOutlet, DashboardComponent, HeaderComponent, SidebarComponent, PagesComponent],
    templateUrl: './app.component.html',
    changeDetection: ChangeDetectionStrategy.Eager,
    styleUrls: ['./app.component.css']
})
export class AppComponent {
  AppName = 'BOATCO2';

  /** Shown under the map only if Leaflet itself fails to load/initialise. */
  mapError = signal<string | null>(null);

  private map: any; // Leaflet map, dynamically imported (browser only)
  private leaflet: any;
  private tileLayer: any;
  private routeLayer: any;
  private shipAnimation: number | undefined;

  constructor(
    public globals: GlobalsService,
    private theme: ThemeService,
  ) {
    // Redraw the route whenever a new estimate arrives.
    effect(() => {
      const estimate = this.globals.estimate();
      if (estimate && this.map && this.leaflet) {
        this.drawRoute(estimate);
      }
    });

    // Swap the basemap styling when the theme changes (dark tile filter).
    effect(() => {
      const theme = this.theme.theme();
      if (this.map && this.leaflet) {
        this.setBasemap(theme);
      }
    });

    // Leaflet needs a re-measure after being hidden on other pages.
    effect(() => {
      if (this.globals.view() === 'dashboard' && this.map) {
        requestAnimationFrame(() => this.map?.invalidateSize());
      }
    });

    // Switching section replaces the whole screen: jump back to the top so
    // the new section is visible immediately, not after scrolling up.
    let firstView = true;
    effect(() => {
      this.globals.view();
      if (firstView) {
        firstView = false;
        return;
      }
      if (typeof window !== 'undefined') {
        requestAnimationFrame(() => {
          window.scrollTo({ top: 0, left: 0, behavior: 'instant' as ScrollBehavior });
          document.querySelector('.sidebar')?.scrollTo({ top: 0 });
        });
      }
    });

    // afterNextRender only runs in the browser, once the #map element is
    // laid out, so Leaflet measures the container correctly (and the
    // server-prerendered page never tries to initialise a map).
    afterNextRender(() => {
      this.prewarmBackend();
      void this.initMap();
    });
  }

  /**
   * Fire-and-forget health check on load so a cold backend instance warms
   * up while the user picks a ship and ports, instead of after they press
   * "Estimate CO₂". Errors are ignored: the real requests retry/report.
   */
  private prewarmBackend(): void {
    try {
      void fetch(`${environment.apiBaseUrl}/warm`, {
        method: 'GET',
        credentials: 'same-origin',
      }).catch(() => undefined);
    } catch {
      /* fetch unavailable: nothing to warm */
    }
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
        worldCopyJump: true,
      });

      this.setBasemap(this.theme.theme());

      // Re-measure once hydration/layout has settled, in case the
      // container size changed after initialisation.
      requestAnimationFrame(() => this.map?.invalidateSize());

      const estimate = this.globals.estimate();
      if (estimate) {
        this.drawRoute(estimate);
      }
    } catch {
      this.mapError.set(
        'The map could not be loaded. You can still run an estimate — the result will appear above.',
      );
    }
  }

  /**
   * OpenStreetMap standard tiles (key-free). CARTO basemaps were dropped
   * 16 Dec 2026: they now serve "API KEY REQUIRED" placeholder tiles.
   * Dark mode is a CSS filter on the tile pane only (see app.component.css),
   * so the route/markers keep their colours.
   */
  private setBasemap(theme: 'light' | 'dark'): void {
    const L = this.leaflet;
    if (!this.tileLayer) {
      this.tileLayer = L.tileLayer(
        'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
        {
          maxZoom: 19,
          attribution:
            '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        },
      );
      this.tileLayer.addTo(this.map);
      this.tileLayer.bringToBack();
    }
    this.map
      ?.getContainer()
      .classList.toggle('map-dark-tiles', theme === 'dark');
  }

  private drawRoute(estimate: VoyageEstimate): void {
    const L = this.leaflet;
    if (this.shipAnimation !== undefined) {
      cancelAnimationFrame(this.shipAnimation);
      this.shipAnimation = undefined;
    }
    this.routeLayer?.remove();

    // GeoJSON coordinates are [longitude, latitude]; Leaflet wants [lat, lon].
    const latLngs: LatLng[] = estimate.route_geojson.geometry.coordinates.map(
      ([lon, lat]) => [lat, lon] as LatLng,
    );
    if (latLngs.length < 2) {
      return;
    }
    const reduced = prefersReducedMotion();
    const durationMs = 1900;

    // Cumulative route length, for gradient fractions and ship travel.
    const cumulative = [0];
    for (let i = 1; i < latLngs.length; i++) {
      cumulative.push(
        cumulative[i - 1] + L.latLng(latLngs[i - 1]).distanceTo(L.latLng(latLngs[i])),
      );
    }
    const total = cumulative[cumulative.length - 1] || 1;
    const fractionAt = (index: number) => cumulative[index] / total;

    const layers: any[] = [];

    // Soft glow under the line.
    layers.push(
      L.polyline(latLngs, {
        color: '#2f6bff',
        weight: 11,
        opacity: 0.18,
        className: 'bc-route-glow',
        interactive: false,
      }),
    );

    // Gradient line: Leaflet polylines are single-colour, so the route is
    // split into segments coloured along the teal -> pink gradient. Each
    // segment draws itself in (stroke-dashoffset, pathLength=1) with a
    // delay proportional to its position along the route.
    const segmentCount = Math.min(44, latLngs.length - 1);
    const segments: { layer: any; from: number; to: number }[] = [];
    for (let s = 0; s < segmentCount; s++) {
      const start = Math.floor((s * (latLngs.length - 1)) / segmentCount);
      const end = Math.floor(((s + 1) * (latLngs.length - 1)) / segmentCount);
      const points = latLngs.slice(start, Math.max(end + 1, start + 2));
      const from = fractionAt(start);
      const to = fractionAt(Math.min(end, latLngs.length - 1));
      const layer = L.polyline(points, {
        color: routeColor((from + to) / 2),
        weight: 4,
        opacity: 0.95,
        className: 'bc-route-seg',
        interactive: false,
      });
      segments.push({ layer, from, to });
      layers.push(layer);
    }

    // Subtle marching-ants flow overlay once the line has drawn.
    if (!reduced) {
      layers.push(
        L.polyline(latLngs, {
          color: '#ffffff',
          weight: 1.6,
          opacity: 0.5,
          dashArray: '1 13',
          className: 'bc-route-flow',
          interactive: false,
        }),
      );
    }

    // Pulse pins at both ends, labelled with the port names.
    const pin = (at: LatLng, kind: 'origin' | 'dest', label: string) =>
      L.marker(at, {
        icon: L.divIcon({
          className: 'bc-pin-wrap',
          html: `<div class="bc-pin bc-pin-${kind}"></div>`,
          iconSize: [18, 18],
          iconAnchor: [9, 9],
        }),
        keyboard: false,
      }).bindTooltip(label, {
        direction: 'top',
        offset: [0, -12],
        className: 'bc-port-tip',
      });
    layers.push(pin(latLngs[0], 'origin', estimate.origin.port));
    layers.push(pin(latLngs[latLngs.length - 1], 'dest', estimate.destination.port));

    // Ship marker: travels the route while it draws, then rests at the
    // destination. Reduced motion: placed at the destination straight away.
    const ship = L.marker(reduced ? latLngs[latLngs.length - 1] : latLngs[0], {
      icon: L.divIcon({
        className: 'bc-ship-wrap',
        html: `<div class="bc-ship">${SHIP_SVG}</div>`,
        iconSize: [34, 34],
        iconAnchor: [17, 17],
      }),
      keyboard: false,
      interactive: false,
      zIndexOffset: 1000,
    });
    layers.push(ship);

    this.routeLayer = L.layerGroup(layers).addTo(this.map);

    if (!reduced) {
      // Kick off the draw-in on the rendered SVG paths.
      const glowEl = layers[0].getElement?.() as SVGPathElement | undefined;
      if (glowEl) {
        glowEl.setAttribute('pathLength', '1');
        glowEl.style.strokeDasharray = '1';
        glowEl.style.strokeDashoffset = '1';
        glowEl.style.animation = `bc-draw ${durationMs}ms linear forwards`;
      }
      for (const { layer, from, to } of segments) {
        const el = layer.getElement?.() as SVGPathElement | undefined;
        if (!el) continue;
        el.setAttribute('pathLength', '1');
        el.style.strokeDasharray = '1';
        el.style.strokeDashoffset = '1';
        const segMs = Math.max(60, (to - from) * durationMs);
        el.style.animation = `bc-draw ${segMs}ms linear ${from * durationMs}ms forwards`;
      }
      this.animateShip(ship, latLngs, cumulative, total, durationMs);
    }

    this.map.fitBounds(L.latLngBounds(latLngs), {
      padding: [44, 44],
      maxZoom: 9,
      animate: !reduced,
      duration: 0.9,
    });
  }

  /** Move the ship marker along the route with an ease-in-out profile. */
  private animateShip(
    ship: any,
    latLngs: LatLng[],
    cumulative: number[],
    total: number,
    durationMs: number,
  ): void {
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
      const target = eased * total;
      let i = 1;
      while (i < cumulative.length - 1 && cumulative[i] < target) i++;
      const legLength = cumulative[i] - cumulative[i - 1] || 1;
      const legT = (target - cumulative[i - 1]) / legLength;
      const [lat1, lon1] = latLngs[i - 1];
      const [lat2, lon2] = latLngs[i];
      ship.setLatLng([lat1 + (lat2 - lat1) * legT, lon1 + (lon2 - lon1) * legT]);
      if (t < 1) {
        this.shipAnimation = requestAnimationFrame(step);
      } else {
        this.shipAnimation = undefined;
      }
    };
    this.shipAnimation = requestAnimationFrame(step);
  }
}
