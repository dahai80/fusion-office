import { socket } from '@kit.NetworkKit';
import { resourceManager } from '@kit.LocalizationKit';
import { common } from '@kit.AbilityKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { APP_CATALOG } from '../catalog/AppCatalog';

const DOMAIN: number = 0x0000;
const TAG: string = 'FusionOffice';
const PORT_START: number = 18480;
const PORT_END: number = 18489;

interface HttpRequest {
    method: string;
    path: string;
}

function mimeFor(ext: string): string {
    if (ext === 'html' || ext === 'htm') {
        return 'text/html';
    }
    if (ext === 'js' || ext === 'mjs') {
        return 'text/javascript';
    }
    if (ext === 'css') {
        return 'text/css';
    }
    if (ext === 'json' || ext === 'webmanifest') {
        return 'application/json';
    }
    if (ext === 'png') {
        return 'image/png';
    }
    if (ext === 'jpg' || ext === 'jpeg') {
        return 'image/jpeg';
    }
    if (ext === 'webp') {
        return 'image/webp';
    }
    if (ext === 'ico') {
        return 'image/x-icon';
    }
    if (ext === 'svg') {
        return 'image/svg+xml';
    }
    if (ext === 'woff') {
        return 'font/woff';
    }
    if (ext === 'woff2') {
        return 'font/woff2';
    }
    if (ext === 'ttf' || ext === 'otf') {
        return 'font/ttf';
    }
    if (ext === 'txt') {
        return 'text/plain';
    }
    if (ext === 'gz') {
        return 'application/gzip';
    }
    if (ext === 'wasm') {
        return 'application/wasm';
    }
    return 'application/octet-stream';
}

function extOf(rel: string): string {
    const file: string = rel.substring(rel.lastIndexOf('/') + 1);
    const dot: number = file.lastIndexOf('.');
    if (dot <= 0) {
        return '';
    }
    return file.substring(dot + 1).toLowerCase();
}

function isKnownApp(id: string): boolean {
    for (const app of APP_CATALOG) {
        if (app.id === id) {
            return true;
        }
    }
    return false;
}

// Loopback HTTP server: serves rawfile/apps/<app>/... to the ArkWeb Web
// component over http://127.0.0.1:<port>/<app>/. A real http origin (vs a
// custom-scheme interception) keeps OPFS/IndexedDB durable and gives the
// apps standard service-worker / worker / wasm semantics. Per issue #165.
export class LoopbackServer {
    private server: socket.TCPSocketServer | null = null;
    private rm: resourceManager.ResourceManager | null = null;
    private portValue: number = 0;

    getPort(): number {
        return this.portValue;
    }

    // Tries each port in [PORT_START, PORT_END]; listen() also accepts, so a
    // resolved promise means the port is live. The system may re-allocate the
    // port on bind failure, so the final port is read back via
    // getLocalAddress() instead of trusting the requested one.
    async start(context: common.UIAbilityContext): Promise<number> {
        this.rm = context.resourceManager;
        let lastErr: Error = new Error('no free loopback port');
        for (let port: number = PORT_START; port <= PORT_END; port++) {
            const server: socket.TCPSocketServer = socket.constructTCPSocketServerInstance();
            try {
                await server.listen({ address: '127.0.0.1', port: port, family: 1 });
                const local: socket.NetAddress = await server.getLocalAddress();
                this.portValue = local.port !== undefined ? local.port : port;
                this.server = server;
                server.on('connect', (conn: socket.TCPSocketConnection) => {
                    this.onConnect(conn);
                });
                server.on('error', (err: BusinessError) => {
                    hilog.error(DOMAIN, TAG, 'server error: %{public}s', JSON.stringify(err));
                });
                hilog.info(DOMAIN, TAG, 'listening on 127.0.0.1:%{public}d', this.portValue);
                return this.portValue;
            } catch (e) {
                lastErr = e as Error;
                hilog.warn(DOMAIN, TAG, 'port %{public}d unavailable: %{public}s', port, JSON.stringify(e));
                try {
                    await server.close();
                } catch (e2) {
                    hilog.warn(DOMAIN, TAG, 'cleanup listen failed: %{public}s', JSON.stringify(e2));
                }
            }
        }
        throw lastErr;
    }

    async stop(): Promise<void> {
        const server = this.server;
        if (server === null) {
            return;
        }
        this.server = null;
        try {
            await server.close();
            hilog.info(DOMAIN, TAG, 'loopback server stopped');
        } catch (e) {
            hilog.warn(DOMAIN, TAG, 'stop failed: %{public}s', JSON.stringify(e));
        }
    }

    private onConnect(conn: socket.TCPSocketConnection): void {
        hilog.info(DOMAIN, TAG, 'client connected: %{public}d', conn.clientId);
        conn.on('message', (info: socket.SocketMessageInfo) => {
            this.respond(conn, info.message).then(() => {
                return conn.close();
            }).catch((err: BusinessError) => {
                hilog.error(DOMAIN, TAG, 'request failed: %{public}s', JSON.stringify(err));
                conn.close().catch((e2: BusinessError) => {
                    hilog.error(DOMAIN, TAG, 'close failed: %{public}s', JSON.stringify(e2));
                });
            });
        });
        conn.on('error', (err: BusinessError) => {
            hilog.error(DOMAIN, TAG, 'connection %{public}d error: %{public}s', conn.clientId, JSON.stringify(err));
        });
    }

    private async respond(conn: socket.TCPSocketConnection, data: ArrayBuffer): Promise<void> {
        const req: HttpRequest | null = this.parseRequest(data);
        if (req === null) {
            await this.sendSimple(conn, 400, 'Bad Request');
            return;
        }
        hilog.info(DOMAIN, TAG, '%{public}s %{public}s', req.method, req.path);
        if (req.method !== 'GET' && req.method !== 'HEAD') {
            await this.sendSimple(conn, 405, 'Method Not Allowed');
            return;
        }
        let rel: string | null = this.resolvePath(req.path);
        if (rel === null) {
            await this.sendSimple(conn, 404, 'Not Found');
            return;
        }
        let body: Uint8Array | null = this.readRaw(rel);
        // SPA fallback: extensionless app routes serve the app's index.html.
        if (body === null && extOf(rel) === '') {
            const fallback: string = rel.replace(/\/[^/]*$/, '/index.html');
            const fb: Uint8Array | null = this.readRaw(fallback);
            if (fb !== null) {
                rel = fallback;
                body = fb;
            }
        }
        if (body === null) {
            await this.sendSimple(conn, 404, 'Not Found');
            return;
        }
        const mime: string = mimeFor(extOf(rel));
        const head: ArrayBuffer = this.asciiBytes(
            `HTTP/1.1 200 OK\r\nContent-Type: ${mime}\r\nContent-Length: ${body.byteLength}\r\nConnection: close\r\n\r\n`);
        if (req.method === 'HEAD') {
            await conn.send({ data: head });
            return;
        }
        const out: ArrayBuffer = new ArrayBuffer(head.byteLength + body.byteLength);
        const view: Uint8Array = new Uint8Array(out);
        view.set(new Uint8Array(head), 0);
        view.set(body, head.byteLength);
        await conn.send({ data: out });
        hilog.info(DOMAIN, TAG, '200 %{public}s (%{public}d bytes)', rel, body.byteLength);
    }

    private parseRequest(data: ArrayBuffer): HttpRequest | null {
        const bytes: Uint8Array = new Uint8Array(data);
        const limit: number = Math.min(bytes.length, 8192);
        let text: string = '';
        for (let i: number = 0; i < limit; i++) {
            text += String.fromCharCode(bytes[i]);
        }
        const lineEnd: number = text.indexOf('\r\n');
        if (lineEnd < 0) {
            return null;
        }
        const parts: string[] = text.substring(0, lineEnd).split(' ');
        if (parts.length < 2) {
            return null;
        }
        let path: string = parts[1];
        const q: number = path.indexOf('?');
        if (q >= 0) {
            path = path.substring(0, q);
        }
        const h: number = path.indexOf('#');
        if (h >= 0) {
            path = path.substring(0, h);
        }
        return { method: parts[0].toUpperCase(), path: path };
    }

    // Maps /<app>/<rest> onto rawfile/apps/<app>/<rest>. Rejects traversal
    // and unknown app ids so only bundled content can be served.
    private resolvePath(path: string): string | null {
        const segs: string[] = path.split('/').filter((s: string) => s.length > 0);
        if (segs.length === 0) {
            return null;
        }
        const app: string = segs[0];
        for (const s of segs) {
            if (s === '.' || s === '..') {
                return null;
            }
        }
        if (!isKnownApp(app)) {
            return null;
        }
        const rest: string = segs.slice(1).join('/');
        if (rest.length === 0) {
            return `apps/${app}/index.html`;
        }
        return `apps/${app}/${rest}`;
    }

    private readRaw(rel: string): Uint8Array | null {
        const rm = this.rm;
        if (rm === null) {
            return null;
        }
        try {
            return rm.getRawFileContentSync(rel);
        } catch (e) {
            hilog.info(DOMAIN, TAG, 'miss %{public}s', rel);
            return null;
        }
    }

    private async sendSimple(conn: socket.TCPSocketConnection, code: number, reason: string): Promise<void> {
        const text: string = `${reason}\n`;
        const head: ArrayBuffer = this.asciiBytes(
            `HTTP/1.1 ${code} ${reason}\r\nContent-Type: text/plain\r\nContent-Length: ${text.length}\r\nConnection: close\r\n\r\n${text}`);
        await conn.send({ data: head });
        hilog.info(DOMAIN, TAG, '%{public}d %{public}s', code, reason);
    }

    private asciiBytes(text: string): ArrayBuffer {
        const buf: ArrayBuffer = new ArrayBuffer(text.length);
        const arr: Uint8Array = new Uint8Array(buf);
        for (let i: number = 0; i < text.length; i++) {
            arr[i] = text.charCodeAt(i) & 0xFF;
        }
        return buf;
    }
}

export const loopbackServer: LoopbackServer = new LoopbackServer();
