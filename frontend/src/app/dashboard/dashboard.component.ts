import { Component, effect, signal, ChangeDetectionStrategy } from '@angular/core';
import { CommonModule } from '@angular/common';

import { GlobalsService } from '../globals.service';
import { VoyageEstimate } from '../services/api.service';

/**
 * Illustrative comparison factors (labelled as such in the UI):
 * - a typical passenger car emits ≈4.6 t CO₂ per year (US EPA,
 *   Greenhouse Gas Equivalencies Calculator);
 * - a mature tree absorbs ≈21 kg CO₂ per year (commonly cited
 *   USDA Forest Service figure, ≈48 lb/year).
 */
const CAR_TONNES_PER_YEAR = 4.6;
const TREE_KG_PER_YEAR = 21;
/** Assumed speed for the illustrative sailing-time stat. */
const ASSUMED_KNOTS = 15;

/** Results panel: distance, fuel and CO2 estimate with method/uncertainty. */
@Component({
    selector: 'app-dashboard',
    imports: [CommonModule],
    templateUrl: './dashboard.component.html',
    changeDetection: ChangeDetectionStrategy.Eager,
    styleUrl: './dashboard.component.css'
})
export class DashboardComponent {
  /** Animated counter values (final values are exposed to screen readers). */
  displayDistance = signal(0);
  displayCo2 = signal(0);
  displayFuel = signal(0);
  private counterFrame: number | undefined;

  constructor(public globals: GlobalsService) {
    effect(
      () => {
        const estimate = this.globals.estimate();
        if (estimate) {
          this.animateCounters(estimate);
        } else {
          this.displayDistance.set(0);
          this.displayCo2.set(0);
          this.displayFuel.set(0);
        }
      },
      { allowSignalWrites: true },
    );
  }

  private animateCounters(estimate: VoyageEstimate): void {
    if (this.counterFrame !== undefined) {
      cancelAnimationFrame(this.counterFrame);
      this.counterFrame = undefined;
    }
    const reduced =
      typeof window !== 'undefined' &&
      !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduced || typeof requestAnimationFrame === 'undefined') {
      this.displayDistance.set(estimate.distance_nm);
      this.displayCo2.set(estimate.co2_tonnes);
      this.displayFuel.set(estimate.fuel_tonnes);
      return;
    }
    const durationMs = 950;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = 1 - (1 - t) ** 3; // easeOutCubic
      this.displayDistance.set(estimate.distance_nm * eased);
      this.displayCo2.set(estimate.co2_tonnes * eased);
      this.displayFuel.set(estimate.fuel_tonnes * eased);
      this.counterFrame = t < 1 ? requestAnimationFrame(step) : undefined;
    };
    this.counterFrame = requestAnimationFrame(step);
  }

  /** Uncertainty bar geometry: domain 0 .. high × 1.12. */
  rangeLeft(estimate: VoyageEstimate): number {
    return (estimate.co2_tonnes_low / (estimate.co2_tonnes_high * 1.12)) * 100;
  }
  rangeWidth(estimate: VoyageEstimate): number {
    const domain = estimate.co2_tonnes_high * 1.12;
    return ((estimate.co2_tonnes_high - estimate.co2_tonnes_low) / domain) * 100;
  }
  rangeMarker(estimate: VoyageEstimate): number {
    return (estimate.co2_tonnes / (estimate.co2_tonnes_high * 1.12)) * 100;
  }

  carsEquivalent(estimate: VoyageEstimate): string {
    return formatCount(estimate.co2_tonnes / CAR_TONNES_PER_YEAR);
  }
  treesEquivalent(estimate: VoyageEstimate): string {
    return formatCount(estimate.co2_kg / TREE_KG_PER_YEAR);
  }
  /** Illustrative sailing time at an assumed steady 15 knots. */
  sailingDays(estimate: VoyageEstimate): string {
    const days = estimate.distance_nm / ASSUMED_KNOTS / 24;
    return days < 1
      ? `${Math.max(1, Math.round(days * 24))} hours`
      : `${days.toLocaleString('en-GB', { maximumFractionDigits: 1 })} days`;
  }

  /** Named corridors + inland flag, only when the API actually reports them. */
  routeTags(estimate: VoyageEstimate): string[] {
    const properties = estimate.route_geojson.properties;
    const tags: string[] = [];
    if (properties?.inland_leg) {
      tags.push('Includes inland waterway leg');
    }
    for (const corridor of properties?.corridors_applied ?? []) {
      if (typeof corridor === 'string' && corridor.trim()) {
        tags.push(`Via ${corridor}`);
      }
    }
    return tags;
  }

  async copyShareLink(): Promise<void> {
    const ok = await this.globals.copyShareLink();
    this.globals.showToast(
      ok ? 'Share link copied to clipboard.' : 'Copy failed — the link is in the address bar.',
    );
  }
}

function formatCount(value: number): string {
  if (!Number.isFinite(value) || value <= 0) {
    return '0';
  }
  if (value < 10) {
    return value.toLocaleString('en-GB', { maximumFractionDigits: 1 });
  }
  return Math.round(value).toLocaleString('en-GB');
}
