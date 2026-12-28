import { Component, OnDestroy, signal, ChangeDetectionStrategy } from '@angular/core';
import { GlobalsService } from '../globals.service';
import { ThemeService } from '../theme.service';

@Component({
    selector: 'app-header',
    imports: [],
    templateUrl: './header.component.html',
    changeDetection: ChangeDetectionStrategy.Eager,
    styleUrl: './header.component.css'
})
export class HeaderComponent implements OnDestroy {
  readonly eggActive = signal(false);
  readonly eggMessage = signal('');
  readonly eggAnnouncement = signal('');
  private eggTimer: ReturnType<typeof setTimeout> | undefined;
  private eggCount = 0;
  private readonly messages = ['Toot toot!', 'Fair winds!', 'Mind the wake!', 'Full steam ahead!'];

  constructor(
    public globals: GlobalsService,
    public theme: ThemeService,
  ) {}

  triggerEasterEgg(): void {
    this.eggCount += 1;
    const message = this.messages[(this.eggCount - 1) % this.messages.length];
    this.eggMessage.set(message);
    this.eggAnnouncement.set(message);
    this.eggActive.set(false);
    // Restart the CSS animation on repeated taps.
    requestAnimationFrame(() => this.eggActive.set(true));
    this.playHorn();
    clearTimeout(this.eggTimer);
    this.eggTimer = setTimeout(() => {
      this.eggActive.set(false);
      this.eggAnnouncement.set('');
    }, 2200);
  }

  ngOnDestroy(): void {
    clearTimeout(this.eggTimer);
  }

  private playHorn(): void {
    try {
      const AudioCtor = window.AudioContext ||
        (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtor) return;
      const context = new AudioCtor();
      const gain = context.createGain();
      gain.gain.setValueAtTime(0.0001, context.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.08, context.currentTime + 0.04);
      gain.gain.setValueAtTime(0.08, context.currentTime + 0.42);
      gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + 0.62);
      gain.connect(context.destination);
      [174.61, 220].forEach((frequency) => {
        const oscillator = context.createOscillator();
        oscillator.type = 'triangle';
        oscillator.frequency.value = frequency;
        oscillator.connect(gain);
        oscillator.start();
        oscillator.stop(context.currentTime + 0.65);
      });
      window.setTimeout(() => void context.close(), 800);
    } catch {
      // Sound is a bonus; the visual easter egg still works without it.
    }
  }
}
