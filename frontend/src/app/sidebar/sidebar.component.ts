import { Component, Inject, OnDestroy, OnInit, PLATFORM_ID, computed, signal, ChangeDetectionStrategy } from '@angular/core';
import {
  EMPTY,
  Subject,
  Subscription,
  catchError,
  debounceTime,
  distinctUntilChanged,
  retry,
  switchMap,
  timer,
} from 'rxjs';
import { CommonModule, isPlatformBrowser } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { NgSelectModule } from '@ng-select/ng-select';

import { GlobalsService } from '../globals.service';
import { ApiService, Port, Ship } from '../services/api.service';

interface ExampleRoute {
  label: string;
  note: string;
  fromLocode: string;
  toLocode: string;
}

const EXAMPLE_ROUTES: ExampleRoute[] = [
  { label: 'Algeciras → Rotterdam', note: 'short sea', fromLocode: 'ESALG', toLocode: 'NLRTM' },
  { label: 'Rotterdam → Duisburg', note: 'inland', fromLocode: 'NLRTM', toLocode: 'DEDUI' },
  { label: 'Rotterdam → Hong Kong', note: 'long haul', fromLocode: 'NLRTM', toLocode: 'HKHKG' },
];

@Component({
    selector: 'app-sidebar',
    imports: [CommonModule, NgSelectModule, FormsModule],
    templateUrl: './sidebar.component.html',
    changeDetection: ChangeDetectionStrategy.Eager,
    styleUrls: ['./sidebar.component.css']
})
export class SidebarComponent implements OnInit, OnDestroy {
  /** Persistent, user-friendly error (only after retries are exhausted). */
  loadError = signal<string | null>(null);
  /** True while the port list is loading (including cold-start retries). */
  portsLoading = signal(true);

  /** Ship options come from the server-side search, not a full download. */
  shipOptions = signal<Ship[]>([]);
  shipSearchLoading = signal(false);
  shipTypeahead$ = new Subject<string>();
  private shipSearchSub?: Subscription;
  private portsSub?: Subscription;
  private restoreSub?: Subscription;
  private restoredFromUrl = false;

  /** Ports labelled "Name (CC)" for the dropdowns. */
  portOptions = computed(() =>
    this.globals.portsData().map((port) => ({
      ...port,
      label: `${port.country ? `${port.port} (${port.country})` : port.port}${port.inland ? ' · inland' : ''}`,
    })),
  );

  /** Example chips, resolved against the loaded ports (hidden if absent). */
  examples = computed(() =>
    EXAMPLE_ROUTES.map((example) => ({
      ...example,
      origin: this.portOptions().find((p) => p.locode === example.fromLocode),
      destination: this.portOptions().find((p) => p.locode === example.toLocode),
    })).filter((example) => example.origin && example.destination),
  );

  canEstimate = computed(
    () =>
      !!this.globals.selectedShip() &&
      !!this.globals.originPort() &&
      !!this.globals.destinationPort() &&
      !samePort(this.globals.originPort()!, this.globals.destinationPort()!) &&
      !this.globals.estimating(),
  );

  /** All three selections made (share link is meaningful), even mid-estimate. */
  hasFullSelection = computed(
    () =>
      !!this.globals.selectedShip() &&
      !!this.globals.originPort() &&
      !!this.globals.destinationPort(),
  );

  constructor(
    public globals: GlobalsService,
    private apiService: ApiService,
    @Inject(PLATFORM_ID) private platformId: Object,
  ) {}

  ngOnInit(): void {
    // Never fetch during server prerendering: the relative /api URL cannot
    // resolve there, and the resulting error was baked into the prerendered
    // HTML as a red banner that flashed on every page load.
    if (!isPlatformBrowser(this.platformId)) {
      return;
    }

    this.shipSearchSub = this.shipTypeahead$
      .pipe(
        debounceTime(300),
        distinctUntilChanged(),
        switchMap((term) => {
          this.shipSearchLoading.set(true);
          return this.apiService.searchBoats(term).pipe(
            // Handle the error inside switchMap so one failed search does
            // not kill the typeahead stream for the rest of the session.
            catchError(() => {
              this.shipOptions.set([]);
              this.shipSearchLoading.set(false);
              this.loadError.set(
                'Ship search is unavailable right now. Please wait a moment and try again.',
              );
              return EMPTY;
            }),
          );
        }),
      )
      .subscribe((ships) => {
        this.shipOptions.set(ships);
        this.shipSearchLoading.set(false);
        if (this.globals.portsData().length > 0) {
          this.loadError.set(null);
        }
      });

    this.loadPorts();
  }

  ngOnDestroy(): void {
    this.shipSearchSub?.unsubscribe();
    this.portsSub?.unsubscribe();
    this.restoreSub?.unsubscribe();
  }

  /** Load ports, retrying with backoff to ride out backend cold starts. */
  loadPorts(): void {
    this.portsLoading.set(true);
    this.loadError.set(null);
    this.portsSub?.unsubscribe();
    this.portsSub = this.apiService
      .getPorts()
      .pipe(
        retry({
          count: 4,
          delay: (_error, retryCount) => timer(Math.min(1000 * 2 ** (retryCount - 1), 8000)),
        }),
      )
      .subscribe({
        next: (ports) => {
          this.globals.portsData.set(ports);
          this.portsLoading.set(false);
          this.loadError.set(null);
          this.restoreFromUrl();
        },
        error: () => {
          this.portsLoading.set(false);
          this.loadError.set(
            'The port list could not be loaded. Please check your connection and try again.',
          );
        },
      });
  }

  /**
   * Restore a shared link (?ship=<IMO>&from=<LOCODE>&to=<LOCODE>) once the
   * ports are in. The ship is looked up by IMO via ship search (exact IMO
   * matches rank first); if all three resolve, the estimate runs straight
   * away so the link lands on the result. Unknown values are ignored.
   */
  private restoreFromUrl(): void {
    if (this.restoredFromUrl || typeof window === 'undefined') {
      return;
    }
    this.restoredFromUrl = true;
    const params = new URLSearchParams(window.location.search);
    const from = params.get('from');
    const to = params.get('to');
    const shipImo = params.get('ship');
    if (!from && !to && !shipImo) {
      return;
    }
    const findPort = (value: string | null) =>
      value
        ? this.portOptions().find(
            (p) =>
              p.locode?.toLowerCase() === value.toLowerCase() ||
              p.port.toLowerCase() === value.toLowerCase(),
          )
        : undefined;
    const origin = findPort(from);
    const destination = findPort(to);
    if (origin) this.globals.originPort.set(origin);
    if (destination) this.globals.destinationPort.set(destination);

    if (!shipImo) {
      return;
    }
    this.restoreSub = this.apiService
      .searchBoats(shipImo)
      .pipe(catchError(() => EMPTY))
      .subscribe((ships) => {
        const ship = ships.find((s) => s.imo === shipImo);
        if (!ship) {
          return;
        }
        this.shipOptions.set([ship]);
        this.globals.selectedShip.set(ship);
        if (origin && destination && !samePort(origin, destination)) {
          this.estimate();
        }
      });
  }

  /** ng-select identity: ports by LOCODE/coords, ships by IMO. */
  comparePorts = (a: Port, b: Port) => !!a && !!b && samePort(a, b);
  compareShips = (a: Ship, b: Ship) => !!a && !!b && a.imo === b.imo;

  onSelectShip(ship: Ship | null): void {
    this.globals.selectedShip.set(ship);
    this.globals.syncUrl();
  }

  onSelectOrigin(port: Port | null): void {
    this.globals.originPort.set(port);
    this.globals.syncUrl();
  }

  onSelectDestination(port: Port | null): void {
    this.globals.destinationPort.set(port);
    this.globals.syncUrl();
  }

  swapPorts(): void {
    const origin = this.globals.originPort();
    this.globals.originPort.set(this.globals.destinationPort());
    this.globals.destinationPort.set(origin);
    this.globals.syncUrl();
  }

  /** Example chip: set both ports; estimate at once if a ship is chosen. */
  applyExample(example: { origin?: Port; destination?: Port }): void {
    if (!example.origin || !example.destination) {
      return;
    }
    this.globals.originPort.set(example.origin);
    this.globals.destinationPort.set(example.destination);
    this.globals.syncUrl();
    if (this.globals.selectedShip() && !this.globals.estimating()) {
      this.estimate();
    } else {
      this.globals.showToast('Ports set — now search for a ship to estimate.');
    }
  }

  async copyShareLink(): Promise<void> {
    const ok = await this.globals.copyShareLink();
    this.globals.showToast(
      ok ? 'Share link copied to clipboard.' : 'Copy failed — the link is in the address bar.',
    );
  }

  estimate(): void {
    const ship = this.globals.selectedShip();
    const origin = this.globals.originPort();
    const destination = this.globals.destinationPort();
    if (!ship || !origin || !destination) {
      return;
    }
    this.globals.syncUrl();
    this.globals.estimating.set(true);
    this.globals.estimateError.set(null);
    this.apiService.estimateVoyage(ship, origin, destination).subscribe({
      next: (estimate) => {
        this.globals.estimate.set(estimate);
        this.globals.estimating.set(false);
        // On a phone the result/map sit below the form: bring them into
        // view so the estimate does not appear to do nothing.
        if (typeof window !== 'undefined' && window.innerWidth <= 860) {
          const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
          document.getElementById('results')?.scrollIntoView({
            behavior: reduced ? 'auto' : 'smooth',
            block: 'start',
          });
        }
      },
      error: () => {
        this.globals.estimate.set(null);
        this.globals.estimating.set(false);
        this.globals.estimateError.set(
          'The estimate could not be calculated. Please wait a moment, then try again — or choose different ports.',
        );
      },
    });
  }
}

/** Port identity: LOCODE when both have one (some ports have none),
 *  otherwise name + country + coordinates. */
function samePort(a: Port, b: Port): boolean {
  if (a.locode && b.locode) {
    return a.locode === b.locode;
  }
  return a.port === b.port && a.country === b.country && a.lat === b.lat && a.lon === b.lon;
}
