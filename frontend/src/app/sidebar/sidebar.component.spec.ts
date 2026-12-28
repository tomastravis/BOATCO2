import { ComponentFixture, TestBed, fakeAsync, tick } from '@angular/core/testing';
import { Observable, defer, of, throwError } from 'rxjs';

import { ApiService, Port } from '../services/api.service';
import { SidebarComponent } from './sidebar.component';

const samplePorts: Port[] = [
  { port: 'Algeciras', country: 'ES', locode: 'ESALG', lat: 36.13, lon: -5.45 },
];

describe('SidebarComponent', () => {
  let component: SidebarComponent;
  let fixture: ComponentFixture<SidebarComponent>;
  let getPortsCalls: number;
  let getPortsImpl: () => Observable<Port[]>;

  beforeEach(async () => {
    getPortsCalls = 0;
    getPortsImpl = () => of(samplePorts);
    await TestBed.configureTestingModule({
      imports: [SidebarComponent],
      providers: [
        {
          provide: ApiService,
          useValue: {
            // defer: retry() resubscribes, so count each subscription attempt.
            getPorts: () =>
              defer(() => {
                getPortsCalls++;
                return getPortsImpl();
              }),
            searchBoats: () => of([]),
            estimateVoyage: () => throwError(() => new Error('unused')),
          },
        },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(SidebarComponent);
    component = fixture.componentInstance;
  });

  it('should create and load ports without an error banner', () => {
    fixture.detectChanges();
    expect(component).toBeTruthy();
    expect(component.portsLoading()).toBe(false);
    expect(component.loadError()).toBeNull();
    expect(component.portOptions().length).toBe(1);
  });

  it('retries port loading with backoff and recovers from a cold start', fakeAsync(() => {
    let attempts = 0;
    getPortsImpl = () =>
      ++attempts < 3 ? throwError(() => new Error('cold start')) : of(samplePorts);

    fixture.detectChanges();
    // Still loading (no error shown) while retries are in flight.
    expect(component.portsLoading()).toBe(true);
    expect(component.loadError()).toBeNull();

    tick(1000); // first backoff
    tick(2000); // second backoff -> success
    expect(component.portsLoading()).toBe(false);
    expect(component.loadError()).toBeNull();
    expect(component.portOptions().length).toBe(1);
    expect(getPortsCalls).toBe(3);
  }));

  it('shows a friendly persistent error only after retries are exhausted', fakeAsync(() => {
    getPortsImpl = () => throwError(() => new Error('down'));

    fixture.detectChanges();
    tick(1000 + 2000 + 4000 + 8000);
    expect(component.portsLoading()).toBe(false);
    expect(component.loadError()).toContain('port list could not be loaded');
    expect(component.loadError()).not.toContain('backend');
    expect(getPortsCalls).toBe(5); // initial attempt + 4 retries
  }));
});
