import { TestBed } from '@angular/core/testing';

import { ThemeService } from './theme.service';

describe('ThemeService', () => {
  it('should be created and toggle between light and dark', () => {
    const service = TestBed.inject(ThemeService);
    expect(service).toBeTruthy();
    const before = service.theme();
    service.toggle();
    expect(service.theme()).not.toBe(before);
    expect(document.documentElement.dataset['theme']).toBe(service.theme());
    service.toggle();
    expect(service.theme()).toBe(before);
  });
});
