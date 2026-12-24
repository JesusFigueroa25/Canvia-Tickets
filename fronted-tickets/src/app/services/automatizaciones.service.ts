import { inject, Injectable } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable } from 'rxjs';
import { UserService } from './user.service';
import {
  AccionSesion, EstadoWorker, CoherenciaCache, ConfiguracionAutomatizacion, EjecucionAceptada,
  EjecucionAutomatizacion, GuardarConfiguracion, SolicitudEjecucion,
} from '../models/automatizaciones';

@Injectable({ providedIn: 'root' })
export class AutomatizacionesService {
  private readonly http = inject(HttpClient);
  private readonly user = inject(UserService);
  private opciones() {
    const token = this.user.getToken();
    return { headers: token ? new HttpHeaders({ Authorization: `Bearer ${token}` }) : new HttpHeaders() };
  }
  private readonly apiUrl = 'api/automatizaciones';

  obtenerConfig(): Observable<ConfiguracionAutomatizacion> {
    return this.http.get<ConfiguracionAutomatizacion>(`${this.apiUrl}/config`, this.opciones());
  }
  guardarConfig(body: GuardarConfiguracion): Observable<ConfiguracionAutomatizacion> {
    return this.http.put<ConfiguracionAutomatizacion>(`${this.apiUrl}/config`, body, this.opciones());
  }
  historial(): Observable<EjecucionAutomatizacion[]> {
    return this.http.get<EjecucionAutomatizacion[]>(`${this.apiUrl}/historial`, this.opciones());
  }
  ejecutar(body: SolicitudEjecucion): Observable<EjecucionAceptada> {
    return this.http.post<EjecucionAceptada>(`${this.apiUrl}/ejecutar`, body, this.opciones());
  }
  estadoWorker(): Observable<EstadoWorker> {
    return this.http.get<EstadoWorker>(`${this.apiUrl}/estado`, this.opciones());
  }
  accionSesion(accion: AccionSesion): Observable<{id: string; estado: string}> {
    return this.http.post<{id: string; estado: string}>(`${this.apiUrl}/sesion`, { accion }, this.opciones());
  }
  coherenciaCache(): Observable<CoherenciaCache> {
    return this.http.get<CoherenciaCache>(`${this.apiUrl}/coherencia-cache`, this.opciones());
  }
}


