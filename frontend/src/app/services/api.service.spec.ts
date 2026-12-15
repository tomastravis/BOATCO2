import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';

import { ApiService } from './api.service';
import { environment } from '../../environments/environment';

describe('ApiService', () => {
  let service: ApiService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(ApiService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => httpMock.verify());

  it('should be created', () => {
    expect(service).toBeTruthy();
  });

  it('posts ship and ports to /estimate_voyage', () => {
    const ship = {
      imo: '5383304',
      name: 'ASTORIA',
      ship_type: 'Passenger ship',
      fuel_kg_per_nm: 139.07,
      co2_kg_per_nm: 442.71,
    };
    const origin = { port: 'Algeciras', country: 'ES', locode: 'ESALG', lat: 36.14, lon: -5.43 };
    const destination = { port: 'Rotterdam', country: 'NL', locode: 'NLRTM', lat: 51.9, lon: 4.49 };

    service.estimateVoyage(ship, origin, destination).subscribe();

    const req = httpMock.expectOne(`${environment.apiBaseUrl}/estimate_voyage`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body.imo).toBe('5383304');
    expect(req.request.body.origin.port).toBe('Algeciras');
    expect(req.request.body.destination.port).toBe('Rotterdam');
    req.flush({});
  });
});
