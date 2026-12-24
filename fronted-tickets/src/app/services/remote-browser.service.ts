import { DOCUMENT } from '@angular/common';
import { inject, Injectable } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { UserService } from './user.service';
import { EstadoNavegador, ReservaNavegador } from '../models/remote-browser';
import { urlWebSocketNavegador } from '../components/pages/automatizaciones/remote-browser.utils';

@Injectable({ providedIn: 'root' })
export class RemoteBrowserService {
  private readonly http = inject(HttpClient);
  private readonly user = inject(UserService);
  private readonly document = inject(DOCUMENT);
  private readonly api = 'api/automatizaciones/navegador';

  private opciones() {
    const token = this.user.getToken();
    return {
      withCredentials: true,
      headers: token ? new HttpHeaders({ Authorization: `Bearer ${token}` }) : new HttpHeaders(),
    };
  }

  estado() { return this.http.get<EstadoNavegador>(`${this.api}/estado`, this.opciones()); }
  conectar() { return this.http.post<ReservaNavegador>(`${this.api}/conectar`, {}, this.opciones()); }
  desconectar() { return this.http.post<{ estado: string }>(`${this.api}/desconectar`, {}, this.opciones()); }
  websocketUrl(): string {
    return urlWebSocketNavegador(this.document.baseURI, this.document.location.origin);
  }
}
