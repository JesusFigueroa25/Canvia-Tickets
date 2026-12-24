import { AfterViewInit, Component, ElementRef, EventEmitter, Input, OnDestroy, Output, ViewChild, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { firstValueFrom, timeout } from 'rxjs';
import { RemoteBrowserService } from '../../../../services/remote-browser.service';
import { UserService } from '../../../../services/user.service';
import { puedeAbrirVisor } from '../remote-browser.utils';
import type RFB from '@novnc/novnc';

type Fase = 'esperando' | 'conectando' | 'conectado' | 'desconectado' | 'error';

@Component({
  selector: 'app-remote-browser-dialog',
  standalone: false,
  templateUrl: './remote-browser-dialog.html',
  styleUrl: './remote-browser-dialog.css',
})
export class RemoteBrowserDialog implements AfterViewInit, OnDestroy {
  @Input() autenticacion = false;
  @Output() cerrado = new EventEmitter<void>();
  @ViewChild('modal', { static: true }) private modal!: ElementRef<HTMLDialogElement>;
  @ViewChild('pantalla', { static: true }) private pantalla!: ElementRef<HTMLDivElement>;
  private readonly service = inject(RemoteBrowserService);
  private readonly user = inject(UserService);
  readonly fase = signal<Fase>('esperando');
  readonly mensaje = signal('Esperando que el worker prepare Chromium…');
  readonly ampliado = signal(false);
  private posicionX = 0;
  private posicionY = 0;

  private arrastre?: {
    pointerId: number;
    inicioX: number;
    inicioY: number;
    posicionX: number;
    posicionY: number;
    rect: DOMRect;
    handle: HTMLElement;
  };
  private vivo = true;
  private intento = 0;
  private rfb?: RFB;
  private timer?: ReturnType<typeof setTimeout>;
  private watchdog?: ReturnType<typeof setTimeout>;
  private readonly tokenInicial = this.user.getToken();

  ngAfterViewInit(): void {
    this.modal.nativeElement.showModal();
    void this.iniciar();
  }

  private vigente(id: number): boolean {
    return this.vivo && this.intento === id && this.tokenInicial !== null && this.user.getToken() === this.tokenInicial;
  }

  async iniciar(): Promise<void> {
    if (!this.vivo || ['conectando', 'conectado'].includes(this.fase())) return;
    if (!this.tokenInicial || this.user.getToken() !== this.tokenInicial) {
      this.fase.set('error'); this.mensaje.set('La sesión de CANVIA no está disponible. Vuelve a ingresar al sistema.'); return;
    }
    this.detenerSocket();
    const id = ++this.intento;
    this.fase.set('esperando');
    this.mensaje.set('Esperando que el worker prepare Chromium…');
    const limite = Date.now() + 90000;
    try {
      const url = this.service.websocketUrl();
      // Carga diferida antes de reservar; el ticket dura solo 30 segundos.
      const { default: RFBClient } = await import('@novnc/novnc');
      if (!this.vigente(id)) return;
      while (this.vigente(id)) {
        const estado = await firstValueFrom(this.service.estado().pipe(timeout(10000)));
        if (!this.vigente(id)) return;
        if (!estado.habilitado) throw new Error('El navegador remoto está deshabilitado.');
        if (puedeAbrirVisor(estado)) break;
        if (estado.visor_conectado || estado.estado === 'OCUPADO') {
          throw new Error('El visor está ocupado. Espera a que se libere antes de volver a abrirlo.');
        }
        if (Date.now() >= limite) throw new Error('Chromium aún no está disponible. Verifica el estado del worker.');
        await new Promise<void>(resolve => setTimeout(resolve, 1500));
      }
      if (!this.vigente(id)) return;
      this.fase.set('conectando');
      this.mensaje.set('Estableciendo conexión con el navegador…');
      // No reintentar una escritura si la respuesta se pierde; la reserva caduca.
      await firstValueFrom(this.service.conectar().pipe(timeout(10000)));
      if (!this.vigente(id)) {
        // La solicitud pudo completar después de que se cerrase el diálogo.
        // Liberar solo si sigue siendo la misma identidad.
        if (this.user.getToken() === this.tokenInicial) this.liberarReserva();
        return;
      }
      let rfb: RFB;
      try {
        rfb = new RFBClient(this.pantalla.nativeElement, url, { wsProtocols: ['binary'] });
      } catch {
        this.liberarReserva();
        throw new Error('No se pudo iniciar el visor.');
      }
      this.rfb = rfb;
      rfb.scaleViewport = true;
      rfb.resizeSession = false;
      rfb.viewOnly = false;
      rfb.focusOnClick = true;
      rfb.addEventListener('connect', () => {
        if (!this.vigente(id) || this.rfb !== rfb) return;
        this.limpiarWatchdog();
        this.fase.set('conectado');
        this.mensaje.set('Navegador conectado');
      });
      rfb.addEventListener('disconnect', () => {
        if (!this.vigente(id) || this.rfb !== rfb) return;
        this.limpiarWatchdog();
        this.rfb = undefined;
        this.fase.set('desconectado');
        this.mensaje.set('Se cerró el visor. La sesión de ServiceAide se comprueba por separado.');
      });
      const errorSeguridad = () => {
        if (!this.vigente(id)) return;
        this.detenerSocket();
        this.fase.set('error');
        this.mensaje.set('El servidor VNC requiere una configuración de seguridad adicional. Contacta al administrador.');
      };
      // No capturar ni solicitar credenciales VNC/SSO en Angular.
      rfb.addEventListener('credentialsrequired', errorSeguridad);
      rfb.addEventListener('securityfailure', errorSeguridad);
      rfb.addEventListener('serververification', errorSeguridad);
      this.watchdog = setTimeout(() => {
        if (!this.vigente(id) || this.fase() !== 'conectando') return;
        this.detenerSocket();
        this.fase.set('error');
        this.mensaje.set('No se completó la conexión remota. Comprueba el servicio VNC.');
      }, 20000);
      this.comprobarIdentidad(id);
    } catch (error) {
      if (!this.vigente(id)) return;
      this.detenerSocket();
      this.fase.set('error');
      this.mensaje.set(error instanceof HttpErrorResponse
        ? (error.status === 409 ? 'El visor está ocupado o el navegador no está disponible.'
          : [401, 403].includes(error.status) ? 'No tienes autorización para usar el visor.'
            : 'El servicio de navegador remoto no está disponible.')
        : error instanceof Error && ['Error'].includes(error.name) ? error.message : 'No se pudo conectar al visor.');
    }
  }

  private comprobarIdentidad(id: number): void {
    this.timer = setTimeout(() => {
      if (!this.vivo || this.intento !== id) return;
      if (!this.vigente(id)) { this.cerrar(); return; }
      if (this.rfb) this.comprobarIdentidad(id);
    }, 1000);
  }
  private liberarReserva(): void {
    // Solo antes de iniciar el socket. Un socket establecido se libera al desconectarse.
    this.service.desconectar().pipe(timeout(5000)).subscribe({ error: () => { } });
  }
  private limpiarWatchdog(): void {
    if (this.watchdog !== undefined) clearTimeout(this.watchdog);
    this.watchdog = undefined;
  }
  private detenerSocket(): void {
    this.limpiarWatchdog();
    if (this.timer !== undefined) clearTimeout(this.timer);
    this.timer = undefined;
    const anterior = this.rfb;
    this.rfb = undefined;
    try { anterior?.disconnect(); } catch { /* El backend libera la conexión al cerrarse o caducar. */ }
  }
  alternarPantalla(): void {
    this.centrarVisor();
    this.ampliado.update(v => !v);
  }
  enfocar(): void { this.rfb?.focus(); }
  cerrar(): void {
    this.detenerSocket();
    this.vivo = false;
    ++this.intento;
    this.modal.nativeElement.close();
    this.cerrado.emit();
  }

  iniciarArrastre(event: PointerEvent): void {
    if (
      this.ampliado() ||
      this.arrastre ||
      !event.isPrimary ||
      event.button !== 0
    ) {
      return;
    }

    const handle = event.currentTarget as HTMLElement;

    handle.setPointerCapture(event.pointerId);

    this.arrastre = {
      pointerId: event.pointerId,
      inicioX: event.clientX,
      inicioY: event.clientY,
      posicionX: this.posicionX,
      posicionY: this.posicionY,
      rect: this.modal.nativeElement.getBoundingClientRect(),
      handle,
    };

    event.preventDefault();
  }

  moverVisor(event: PointerEvent): void {
    const arrastre = this.arrastre;

    if (
      !arrastre ||
      arrastre.pointerId !== event.pointerId ||
      this.ampliado()
    ) {
      return;
    }

    const desplazamientoX = event.clientX - arrastre.inicioX;
    const desplazamientoY = event.clientY - arrastre.inicioY;

    const limiteIzquierdo = -arrastre.rect.left;
    const limiteDerecho = window.innerWidth - arrastre.rect.right;

    const limiteSuperior = -arrastre.rect.top;
    const limiteInferior = window.innerHeight - arrastre.rect.bottom;

    this.posicionX =
      arrastre.posicionX +
      Math.max(
        limiteIzquierdo,
        Math.min(desplazamientoX, limiteDerecho)
      );

    this.posicionY =
      arrastre.posicionY +
      Math.max(
        limiteSuperior,
        Math.min(desplazamientoY, limiteInferior)
      );

    this.modal.nativeElement.style.transform =
      `translate(${this.posicionX}px, ${this.posicionY}px)`;
  }

  finalizarArrastre(event: PointerEvent): void {
    if (this.arrastre?.pointerId === event.pointerId) {
      this.liberarArrastre();
    }
  }

  private liberarArrastre(): void {
    const arrastre = this.arrastre;

    this.arrastre = undefined;

    if (arrastre?.handle.hasPointerCapture(arrastre.pointerId)) {
      arrastre.handle.releasePointerCapture(arrastre.pointerId);
    }
  }

  centrarVisor(): void {
    this.liberarArrastre();

    this.posicionX = 0;
    this.posicionY = 0;

    this.modal.nativeElement.style.transform = '';
  }

  cancelar(event: Event): void { event.preventDefault(); this.cerrar(); }
  ngOnDestroy(): void {
    this.liberarArrastre();
    this.vivo = false;
    ++this.intento;
    this.detenerSocket();
  }
}
