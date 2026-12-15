import { Component, OnDestroy, OnInit, computed, signal } from '@angular/core';
import { Subject, Subscription, debounceTime, distinctUntilChanged, switchMap } from 'rxjs';
import { CommonModule } from '@angular/common';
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
  loadError = signal<string | null>(null);

  /** Ship options come from the server-side search, not a full download. */
  shipOptions = signal<Ship[]>([]);
  shipSearchLoading = signal(false);
  shipTypeahead$ = new Subject<string>();
  private shipSearchSub?: Subscription;

  /** Ports labelled "Name (CC)" for the dropdowns. */
  portOptions = computed(() =>
    this.globals.portsData().map((port) => ({
      ...port,
      label: port.country ? `${port.port} (${port.country})` : port.port,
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
  ) {}

  ngOnInit(): void {
    this.shipSearchSub = this.shipTypeahead$
      .pipe(
        debounceTime(300),
        distinctUntilChanged(),
        switchMap((term) => {
          this.shipSearchLoading.set(true);
          return this.apiService.searchBoats(term);
        }),
      )
      .subscribe({
        next: (ships) => {
          this.shipOptions.set(ships);
          this.shipSearchLoading.set(false);
        },
        error: () => {
          this.shipOptions.set([]);
          this.shipSearchLoading.set(false);
          this.loadError.set(
            'Could not search ships on the backend. Is it running on the configured API URL?',
          );
        },
      });
    this.apiService.getPorts().subscribe({
      next: (ports) => this.globals.portsData.set(ports),
      error: () =>
        this.loadError.set(
          'Could not load ports from the backend. Is it running on the configured API URL?',
        ),
    });
  }

  ngOnDestroy(): void {
    this.shipSearchSub?.unsubscribe();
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
      },
      error: () => {
        this.globals.estimate.set(null);
        this.globals.estimating.set(false);
        this.globals.estimateError.set(
          'The estimate failed. Check the backend is running and try different ports.',
        );
      },
    });
  }
}
