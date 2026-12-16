import { Component, Inject, OnDestroy, OnInit, PLATFORM_ID, computed, signal } from '@angular/core';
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

@Component({
  selector: 'app-sidebar',
  standalone: true,
  imports: [CommonModule, NgSelectModule, FormsModule],
  templateUrl: './sidebar.component.html',
  styleUrls: ['./sidebar.component.css'],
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

  /** Ports labelled "Name (CC)" for the dropdowns. */
  portOptions = computed(() =>
    this.globals.portsData().map((port) => ({
      ...port,
      label: `${port.country ? `${port.port} (${port.country})` : port.port}${port.inland ? ' · inland' : ''}`,
    })),
  );

  canEstimate = computed(
    () =>
      !!this.globals.selectedShip() &&
      !!this.globals.originPort() &&
      !!this.globals.destinationPort() &&
      this.globals.originPort() !== this.globals.destinationPort() &&
      !this.globals.estimating(),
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
        },
        error: () => {
          this.portsLoading.set(false);
          this.loadError.set(
            'The port list could not be loaded. Please check your connection and try again.',
          );
        },
      });
  }

  onSelectShip(ship: Ship | null): void {
    this.globals.selectedShip.set(ship);
  }

  onSelectOrigin(port: Port | null): void {
    this.globals.originPort.set(port);
  }

  onSelectDestination(port: Port | null): void {
    this.globals.destinationPort.set(port);
  }

  estimate(): void {
    const ship = this.globals.selectedShip();
    const origin = this.globals.originPort();
    const destination = this.globals.destinationPort();
    if (!ship || !origin || !destination) {
      return;
    }
    this.globals.estimating.set(true);
    this.globals.estimateError.set(null);
    this.apiService.estimateVoyage(ship, origin, destination).subscribe({
      next: (estimate) => {
        this.globals.estimate.set(estimate);
        this.globals.estimating.set(false);
        // On a phone the result/map sit below the form: bring them into
        // view so the estimate does not appear to do nothing.
        if (typeof window !== 'undefined' && window.innerWidth <= 860) {
          document
            .getElementById('results')
            ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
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
