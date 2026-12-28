import { CommonModule } from '@angular/common';
import { Component, computed, signal, ChangeDetectionStrategy } from '@angular/core';

import { GlobalsService } from '../globals.service';

/**
 * The Project / About us / CO2 Costs Calculator pages.
 * The Main dashboard (calculator form + map) lives in AppComponent.
 */
@Component({
    selector: 'app-pages',
    imports: [CommonModule],
    templateUrl: './pages.component.html',
    changeDetection: ChangeDetectionStrategy.Eager,
    styleUrl: './pages.component.css'
})
export class PagesComponent {
  /** Editable CO2 tonnes; starts from the latest estimate if there is one. */
  tonnes = signal<number | null>(null);
  /** User-entered carbon price in EUR per tonne. No official price is assumed. */
  pricePerTonne = signal<number | null>(null);

  cost = computed(() => {
    const tonnes = this.effectiveTonnes();
    const price = this.pricePerTonne();
    return tonnes !== null && price !== null ? tonnes * price : null;
  });

  constructor(public globals: GlobalsService) {}

  effectiveTonnes(): number | null {
    return this.tonnes() ?? this.globals.estimate()?.co2_tonnes ?? null;
  }

  onNumberInput(event: Event, target: 'tonnes' | 'price'): void {
    const value = (event.target as HTMLInputElement).valueAsNumber;
    const parsed = Number.isFinite(value) && value >= 0 ? value : null;
    if (target === 'tonnes') {
      this.tonnes.set(parsed);
    } else {
      this.pricePerTonne.set(parsed);
    }
  }
}
