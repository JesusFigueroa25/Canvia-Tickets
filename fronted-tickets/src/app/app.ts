import { Component } from '@angular/core';
import { ThemeService } from './services/theme.service';

@Component({
  selector: 'app-root',
  standalone: false,
  styleUrl: './app.css',
  templateUrl: './app.html',
})
export class App {

  title = 'fronted-tickets';

  constructor(themeService: ThemeService) {
    themeService.initialize();
  }

}