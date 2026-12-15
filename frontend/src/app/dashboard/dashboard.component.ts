import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';

import { GlobalsService } from '../globals.service';

/** Results panel: distance, fuel and CO2 estimate with method/uncertainty. */
@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.css',
})
export class DashboardComponent {
  constructor(public globals: GlobalsService) {}
}
