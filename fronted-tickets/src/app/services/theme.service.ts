import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { inject, Injectable, PLATFORM_ID, signal } from '@angular/core';

export type ThemeMode = 'light' | 'dark';

@Injectable({
  providedIn: 'root'
})
export class ThemeService {

  private readonly document = inject(DOCUMENT);
  private readonly platformId = inject(PLATFORM_ID);

  private readonly storageKey = 'canvia.theme';

  private readonly currentTheme = signal<ThemeMode>('light');

  readonly theme = this.currentTheme.asReadonly();

  initialize(): void {
    if (!isPlatformBrowser(this.platformId)) {
      return;
    }

    let theme: ThemeMode = 'light';

    try {
      const savedTheme = localStorage.getItem(this.storageKey);

      if (savedTheme === 'dark' || savedTheme === 'light') {
        theme = savedTheme;
      }
    } catch {
      // Mantener el tema claro si el almacenamiento no está disponible.
    }

    this.applyTheme(theme);
  }

  setTheme(theme: ThemeMode): void {
    if (!isPlatformBrowser(this.platformId)) {
      return;
    }

    this.applyTheme(theme);

    try {
      localStorage.setItem(this.storageKey, theme);
    } catch {
      // El cambio de tema funciona aunque no pueda persistirse.
    }
  }

  toggleTheme(): void {
    this.setTheme(
      this.currentTheme() === 'light' ? 'dark' : 'light'
    );
  }

  private applyTheme(theme: ThemeMode): void {
    this.currentTheme.set(theme);

    this.document.documentElement.setAttribute(
      'data-canvia-theme',
      theme
    );
  }

}