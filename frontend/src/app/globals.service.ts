import { Injectable, signal } from '@angular/core';

import { Port, Ship, VoyageEstimate } from './services/api.service';

export type PageView = 'dashboard' | 'calculator' | 'project' | 'about';

/**
 * Shared application state. The sidebar writes selections here, the app
 * component draws the route on the map, and the dashboard shows the result.
 *
 * Selections are mirrored into the URL (?ship=<IMO>&from=<LOCODE>&to=<LOCODE>)
 * so a route can be shared as a link; the sidebar restores them on load.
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

  /** Transient feedback (e.g. "Link copied"), rendered by AppComponent. */
  toast = signal<string | null>(null);
  private toastTimer: ReturnType<typeof setTimeout> | undefined;

  showToast(message: string): void {
    this.toast.set(message);
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => this.toast.set(null), 3200);
  }

  /** Shareable URL for the current selection (params omitted if unset). */
  shareUrl(): string {
    const params = new URLSearchParams();
    const ship = this.selectedShip();
    const origin = this.originPort();
    const destination = this.destinationPort();
    if (ship) params.set('ship', ship.imo);
    if (origin) params.set('from', origin.locode || origin.port);
    if (destination) params.set('to', destination.locode || destination.port);
    const query = params.toString();
    const base =
      typeof window !== 'undefined'
        ? `${window.location.origin}${window.location.pathname}`
        : '/';
    return query ? `${base}?${query}` : base;
  }

  /** Mirror the current selection into the address bar (no navigation). */
  syncUrl(): void {
    if (typeof window === 'undefined' || !window.history?.replaceState) {
      return;
    }
    try {
      window.history.replaceState(null, '', this.shareUrl());
    } catch {
      /* e.g. sandboxed iframe: sharing still works via copy button */
    }
  }

  /** Copy the share link; resolves false if the clipboard is unavailable. */
  async copyShareLink(): Promise<boolean> {
    this.syncUrl();
    const url = this.shareUrl();
    try {
      await navigator.clipboard.writeText(url);
      return true;
    } catch {
      // Fallback for browsers/contexts without the async clipboard API.
      try {
        const textarea = document.createElement('textarea');
        textarea.value = url;
        textarea.style.position = 'fixed';
        textarea.style.opacity = '0';
        document.body.appendChild(textarea);
        textarea.select();
        const ok = document.execCommand('copy');
        textarea.remove();
        return ok;
      } catch {
        return false;
      }
    }
  }
}
