import { Injectable, signal } from '@angular/core';

export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'boatco2-theme';

/**
 * Light/dark theme. Initial value comes from the pre-paint script in
 * index.html (stored choice, else the system preference); toggling
 * persists the choice, and system changes are followed until the user
 * makes an explicit choice. The map basemap follows this signal.
 */
@Injectable({
  providedIn: 'root',
})
export class ThemeService {
  theme = signal<Theme>('light');
  private userChose = false;

  constructor() {
    if (typeof window === 'undefined' || typeof document === 'undefined') {
      return; // server prerender: light default, corrected pre-paint
    }
    try {
      this.userChose = !!window.localStorage.getItem(STORAGE_KEY);
    } catch {
      this.userChose = false;
    }
    const preset = document.documentElement.dataset['theme'];
    if (preset === 'dark' || preset === 'light') {
      this.theme.set(preset);
    } else if (window.matchMedia?.('(prefers-color-scheme: dark)').matches) {
      this.theme.set('dark');
      this.apply();
    }
    window
      .matchMedia?.('(prefers-color-scheme: dark)')
      .addEventListener?.('change', (event) => {
        if (!this.userChose) {
          this.theme.set(event.matches ? 'dark' : 'light');
          this.apply();
        }
      });
  }

  toggle(): void {
    this.userChose = true;
    this.theme.set(this.theme() === 'dark' ? 'light' : 'dark');
    try {
      window.localStorage.setItem(STORAGE_KEY, this.theme());
    } catch {
      /* storage unavailable: theme still applies for this session */
    }
    this.apply();
  }

  private apply(): void {
    document.documentElement.dataset['theme'] = this.theme();
  }
}
